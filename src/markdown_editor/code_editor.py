import re
import unicodedata
from dataclasses import dataclass

from PySide6.QtCore import QMimeData, QRect, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QInputMethodEvent,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPalette,
    QPen,
    QTextBlockUserData,
    QTextCursor,
    QTextFormat,
    QTextOption,
)
from PySide6.QtWidgets import QInputDialog, QPlainTextEdit, QTextEdit, QWidget

from markdown_editor.markdown_parser import MarkdownParser
from markdown_editor.settings_manager import (
    DEFAULT_EDITOR_INDENT_SIZE,
    EDITOR_MAX_INDENT_SIZE,
    EDITOR_MIN_INDENT_SIZE,
)
from markdown_editor.typography import (
    EDITOR_DEFAULT_FONT_SIZE,
    EDITOR_FONT_SIZE_STEP,
    EDITOR_MAX_FONT_SIZE,
    EDITOR_MIN_FONT_SIZE,
    create_editor_font,
)

_FOLDING_INDICATOR_WIDTH = 18


class _FoldingState(QTextBlockUserData):
    """Store the independent folding state on its heading block."""

    def __init__(self) -> None:
        super().__init__()
        self.collapsed = False


@dataclass
class _FoldingSection:
    """Describe a heading and the exclusive end of its section."""

    level: int
    block_number: int
    end_block_number: int
    collapsed: bool

    @property
    def has_content(self) -> bool:
        """Return whether the section contains at least one following block."""
        return self.end_block_number > self.block_number + 1


class LineNumberArea(QWidget):
    """Widget responsible for displaying editor line numbers."""

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        """Return the preferred size of the line number area."""
        return QSize(self.editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        """Delegate line number painting to the editor."""
        self.editor.line_number_area_paint_event(event)

    def mousePressEvent(self, event):
        """Toggle a heading section when its gutter indicator is clicked."""
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.position().x() < _FOLDING_INDICATOR_WIDTH
            and self.editor._toggle_folding_at_y(round(event.position().y()))
        ):
            event.accept()
            return

        super().mousePressEvent(event)

    def update_font(self):
        """Synchronize the gutter font with the editor font."""
        self.setFont(self.editor.font())
        self.update()


class CodeEditor(QPlainTextEdit):
    """Markdown text editor with line numbers and heading folding."""

    MIN_FONT_SIZE = EDITOR_MIN_FONT_SIZE
    MAX_FONT_SIZE = EDITOR_MAX_FONT_SIZE
    FONT_SIZE_STEP = EDITOR_FONT_SIZE_STEP

    @property
    def match_count(self) -> int:
        """Return the total number of search occurrences."""
        return len(self._search_matches)

    @property
    def current_match_number(self) -> int:
        """Return the one-based index of the active occurrence."""
        if self._current_match_index < 0:
            return 0

        return self._current_match_index + 1

    def __init__(self, parent=None):
        super().__init__(parent)

        # Initialize tab indentation settings.
        self._tab_size = DEFAULT_EDITOR_INDENT_SIZE

        # Initialize the editor font size.
        self._default_font_size = EDITOR_DEFAULT_FONT_SIZE
        self._current_font_size = self._default_font_size

        # Apply the default monospaced font.
        self.setFont(create_editor_font())

        self.line_number_area = LineNumberArea(self)
        self._markdown_parser = MarkdownParser()
        self._folding_sections = []
        self._folding_sections_by_block = {}
        self._updating_folding = False

        self._gutter_background = QColor("#eeeeee")
        self._gutter_foreground = QColor("#666666")
        self._placeholder_color = QColor("#666666")
        self._placeholder_text = ""

        # Initialize search state.
        self._search_matches = []
        self._current_match_index = -1
        self._highlight_all_matches = False

        # Connect document and viewport events.
        self.blockCountChanged.connect(self.update_line_number_area_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.textChanged.connect(self._refresh_folding_structure)

        # Initialize the gutter width.
        self.update_line_number_area_width()

        # Initialize default search highlight colors.
        self._search_highlight_color = QColor("#808080")
        self._current_match_color = QColor("#686868")

        self._current_line_background = QColor("#f1f5f9")
        self.cursorPositionChanged.connect(self.highlight_current_line)
        self.cursorPositionChanged.connect(self.line_number_area.update)
        self.cursorPositionChanged.connect(self._reveal_cursor_sections)

        self.highlight_current_line()
        self._refresh_folding_structure()

    @property
    def tab_size(self) -> int:
        """Return the number of spaces used for tab indentation."""
        return self._tab_size

    def set_tab_size(self, size: int) -> None:
        """Set the number of spaces used for tab indentation."""
        if not isinstance(size, int) or isinstance(size, bool):
            raise ValueError("Tab size must be an integer.")

        if not EDITOR_MIN_INDENT_SIZE <= size <= EDITOR_MAX_INDENT_SIZE:
            raise ValueError(
                f"Tab size must be between {EDITOR_MIN_INDENT_SIZE} and {EDITOR_MAX_INDENT_SIZE}."
            )

        self._tab_size = size

    def indent_selection(self) -> None:
        """Indent the selected lines or insert spaces at the cursor."""
        cursor = self.textCursor()

        # Insert spaces directly when no text is selected.
        if not cursor.hasSelection():
            cursor.insertText(" " * self._tab_size)
            return

        self._change_selection_indentation(indent=True)

    def unindent_selection(self) -> None:
        """Unindent the selected lines or the current line."""
        self._change_selection_indentation(indent=False)

    def _change_selection_indentation(self, indent: bool) -> None:
        """Change indentation while preserving the cursor and selection."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()
        document = self.document()

        selection_start = cursor.selectionStart()
        selection_end = cursor.selectionEnd()

        start_block = document.findBlock(selection_start)
        end_block = document.findBlock(selection_end)

        # Exclude the last block when the selection ends at its beginning.
        if (
            cursor.hasSelection()
            and selection_end == end_block.position()
            and end_block != start_block
        ):
            end_block = end_block.previous()

        blocks = []
        block = start_block

        while block.isValid():
            blocks.append(block)

            if block == end_block:
                break

            block = block.next()

        # Store endpoint offsets relative to their original blocks.
        anchor_position = cursor.anchor()
        cursor_position = cursor.position()

        anchor_block = document.findBlock(anchor_position)
        position_block = document.findBlock(cursor_position)

        anchor_offset = anchor_position - anchor_block.position()
        position_offset = cursor_position - position_block.position()

        changes = {}

        # Apply all indentation changes as a single undo operation.
        cursor.beginEditBlock()

        for block in reversed(blocks):
            block_cursor = QTextCursor(block)
            block_cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)

            if indent:
                block_cursor.insertText(" " * self._tab_size)
                changes[block.blockNumber()] = self._tab_size
            else:
                text = block.text()
                spaces_to_remove = min(
                    len(text) - len(text.lstrip(" ")),
                    self._tab_size,
                )

                if spaces_to_remove:
                    block_cursor.movePosition(
                        QTextCursor.MoveOperation.Right,
                        QTextCursor.MoveMode.KeepAnchor,
                        spaces_to_remove,
                    )
                    block_cursor.removeSelectedText()

                changes[block.blockNumber()] = spaces_to_remove

        cursor.endEditBlock()

        # Restore the original selection orientation and relative positions.
        updated_anchor_block = document.findBlockByNumber(anchor_block.blockNumber())
        updated_position_block = document.findBlockByNumber(position_block.blockNumber())

        anchor_adjustment = changes.get(anchor_block.blockNumber(), 0)
        position_adjustment = changes.get(position_block.blockNumber(), 0)

        if indent:
            new_anchor = updated_anchor_block.position() + anchor_offset + anchor_adjustment
            new_position = updated_position_block.position() + position_offset + position_adjustment
        else:
            new_anchor = updated_anchor_block.position() + max(0, anchor_offset - anchor_adjustment)
            new_position = updated_position_block.position() + max(
                0, position_offset - position_adjustment
            )

        restored_cursor = QTextCursor(document)
        restored_cursor.setPosition(new_anchor)
        restored_cursor.setPosition(
            new_position,
            QTextCursor.MoveMode.KeepAnchor,
        )

        self.setTextCursor(restored_cursor)

    def set_search_colors(self, highlight_color, current_match_color):
        """Update search highlight colors according to the selected theme."""
        self._search_highlight_color = QColor(highlight_color)
        self._current_match_color = QColor(current_match_color)

        self._update_extra_selections()

    def search_text(
        self,
        search_text: str,
        case_sensitive: bool = False,
        accent_sensitive: bool = True,
        highlight_all: bool = False,
        preferred_selection: tuple[int, int] | None = None,
    ) -> int:
        """Find all occurrences of the requested text."""

        self._search_matches.clear()
        self._current_match_index = -1
        self._highlight_all_matches = highlight_all

        if not search_text:
            self._update_extra_selections()
            return 0

        document_text = self.toPlainText()

        normalized_document, position_map = self._normalize_search_text(
            document_text,
            case_sensitive,
            accent_sensitive,
        )

        normalized_query, _ = self._normalize_search_text(
            search_text,
            case_sensitive,
            accent_sensitive,
        )

        if not normalized_query:
            self._update_extra_selections()
            return 0

        # Find every occurrence in the normalized document.
        search_position = 0

        while True:
            match_position = normalized_document.find(
                normalized_query,
                search_position,
            )

            if match_position == -1:
                break

            match_end = match_position + len(normalized_query)

            original_start = position_map[match_position][0]
            original_end = position_map[match_end - 1][1]

            self._search_matches.append((original_start, original_end))

            # Advance by one character to allow overlapping matches.
            search_position = match_position + 1

        if self._search_matches:
            # Preserve the requested occurrence when it still exists.
            if preferred_selection in self._search_matches:
                self._current_match_index = self._search_matches.index(preferred_selection)
            else:
                self._current_match_index = 0

            self._select_current_match()

        self._update_extra_selections()

        return len(self._search_matches)

    def find_next(self) -> bool:
        """Select the next search occurrence."""

        if not self._search_matches:
            return False

        self._current_match_index = (self._current_match_index + 1) % len(self._search_matches)

        self._select_current_match()
        self._update_extra_selections()

        return True

    def find_previous(self) -> bool:
        """Select the previous search occurrence."""

        if not self._search_matches:
            return False

        self._current_match_index = (self._current_match_index - 1) % len(self._search_matches)

        self._select_current_match()
        self._update_extra_selections()

        return True

    def _select_current_match(self):
        """Select the currently active search occurrence."""

        if self._current_match_index < 0:
            return

        start, end = self._search_matches[self._current_match_index]

        cursor = QTextCursor(self.document())
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)

        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def _refresh_folding_structure(self) -> None:
        """Rebuild heading section ranges after a document text change."""
        headings = self._markdown_parser.extract_headings(self.toPlainText())
        sections = []
        active_sections = []
        heading_blocks = set()

        for heading in headings:
            block_number = heading.line_number - 1
            block = self.document().findBlockByNumber(block_number)

            if not block.isValid():
                continue

            heading_blocks.add(block_number)
            state = block.userData()
            if not isinstance(state, _FoldingState):
                state = _FoldingState()
                block.setUserData(state)

            section = _FoldingSection(
                level=heading.level,
                block_number=block_number,
                end_block_number=self.blockCount(),
                collapsed=state.collapsed,
            )

            while active_sections and active_sections[-1].level >= heading.level:
                active_sections.pop().end_block_number = block_number

            sections.append(section)
            active_sections.append(section)

        self._folding_sections = sections
        self._folding_sections_by_block = {section.block_number: section for section in sections}
        self._apply_folding_visibility(heading_blocks)
        self._reveal_cursor_sections()

    def _apply_folding_visibility(self, heading_blocks=None) -> None:
        """Apply visibility from collapsed section ranges without changing text."""
        if self._updating_folding:
            return

        self._updating_folding = True
        collapsed_ends = []
        sections_by_block = self._folding_sections_by_block
        block = self.document().begin()
        block_number = 0
        dirty_start = None
        dirty_end = 0

        try:
            while block.isValid():
                while collapsed_ends and collapsed_ends[-1] <= block_number:
                    collapsed_ends.pop()

                visible = not collapsed_ends
                if block.isVisible() != visible:
                    block.setVisible(visible)
                    block.setLineCount(1 if visible else 0)
                    dirty_start = block.position() if dirty_start is None else dirty_start
                    dirty_end = block.position() + block.length()

                if heading_blocks is not None and block_number not in heading_blocks:
                    if isinstance(block.userData(), _FoldingState):
                        block.setUserData(None)

                section = sections_by_block.get(block_number)
                if section is not None and section.collapsed and section.has_content:
                    collapsed_ends.append(section.end_block_number)

                block = block.next()
                block_number += 1
        finally:
            self._updating_folding = False

        if dirty_start is not None:
            self.document().markContentsDirty(dirty_start, dirty_end - dirty_start)

        self.viewport().update()
        self.line_number_area.update()

    def _set_section_collapsed(self, section: _FoldingSection, collapsed: bool) -> None:
        """Update a section's stored state and recalculate visible blocks."""
        if not section.has_content or section.collapsed == collapsed:
            return

        section.collapsed = collapsed
        block = self.document().findBlockByNumber(section.block_number)
        state = block.userData()
        if isinstance(state, _FoldingState):
            state.collapsed = collapsed

        self._apply_folding_visibility()

    def _toggle_folding_at_y(self, y: int) -> bool:
        """Toggle the heading indicator under a gutter coordinate."""
        block = self.firstVisibleBlock()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())

        while block.isValid() and top <= y:
            height = round(self.blockBoundingRect(block).height())
            if block.isVisible() and top <= y < top + height:
                section = self._folding_sections_by_block.get(block.blockNumber())
                if section is None or not section.has_content:
                    return False

                if not section.collapsed:
                    if self._cursor_intersects_section_content(self.textCursor(), section):
                        heading_cursor = QTextCursor(
                            self.document().findBlockByNumber(section.block_number)
                        )
                        heading_cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
                        self.setTextCursor(heading_cursor)

                self._set_section_collapsed(section, not section.collapsed)
                return True

            block = block.next()
            top += height

        return False

    def _cursor_intersects_section_content(
        self,
        cursor: QTextCursor,
        section: _FoldingSection,
    ) -> bool:
        """Return whether a cursor or selection reaches a section's folded content."""
        heading = self.document().findBlockByNumber(section.block_number)
        end_block = self.document().findBlockByNumber(section.end_block_number)
        content_start = heading.position() + heading.length()
        content_end = (
            end_block.position() if end_block.isValid() else self.document().characterCount()
        )

        if cursor.hasSelection():
            return cursor.selectionStart() < content_end and cursor.selectionEnd() > content_start

        return content_start <= cursor.position() < content_end

    def _expand_sections_for_cursor(self, cursor: QTextCursor, include_heading: bool) -> bool:
        """Expand collapsed sections intersecting the cursor or its selection."""
        if not include_heading and not cursor.hasSelection() and cursor.block().isVisible():
            return False

        if cursor.hasSelection():
            start_block = self.document().findBlock(cursor.selectionStart()).blockNumber()
            end_block = self.document().findBlock(cursor.selectionEnd()).blockNumber()
        else:
            start_block = end_block = cursor.blockNumber()

        changed = False
        for section in self._folding_sections:
            if not section.collapsed:
                continue

            intersects_content = self._cursor_intersects_section_content(cursor, section)
            intersects_heading = (
                include_heading and start_block <= section.block_number <= end_block
            )

            if intersects_content or intersects_heading:
                section.collapsed = False
                block = self.document().findBlockByNumber(section.block_number)
                state = block.userData()
                if isinstance(state, _FoldingState):
                    state.collapsed = False
                changed = True

        if changed:
            self._apply_folding_visibility()

        return changed

    def _reveal_cursor_sections(self) -> None:
        """Reveal folded content when cursor navigation or selection reaches it."""
        if self._updating_folding:
            return

        self._expand_sections_for_cursor(self.textCursor(), include_heading=False)

    def _prepare_edit_in_folded_section(self) -> None:
        """Reveal folded content before an edit targets it or its heading."""
        self._expand_sections_for_cursor(self.textCursor(), include_heading=True)

    @staticmethod
    def _is_editing_key(event: QKeyEvent) -> bool:
        """Return whether a key event can change document text."""
        if event.key() in (
            Qt.Key.Key_Backspace,
            Qt.Key.Key_Delete,
            Qt.Key.Key_Tab,
            Qt.Key.Key_Backtab,
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
        ):
            return True

        if any(
            event.matches(sequence)
            for sequence in (
                QKeySequence.StandardKey.Cut,
                QKeySequence.StandardKey.Paste,
                QKeySequence.StandardKey.Undo,
                QKeySequence.StandardKey.Redo,
            )
        ):
            return True

        modifiers = event.modifiers()
        return bool(event.text()) and not modifiers & (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier
        )

    def insertFromMimeData(self, source: QMimeData) -> None:
        """Reveal a folded target before inserting pasted content."""
        self._prepare_edit_in_folded_section()
        super().insertFromMimeData(source)

    def inputMethodEvent(self, event: QInputMethodEvent) -> None:
        """Reveal a folded target before committing input-method text."""
        if event.commitString():
            self._prepare_edit_in_folded_section()

        super().inputMethodEvent(event)

    def cut(self) -> None:
        """Reveal a folded target before removing selected text."""
        self._prepare_edit_in_folded_section()
        super().cut()

    def undo(self) -> None:
        """Reveal a folded target before undoing a document edit."""
        self._prepare_edit_in_folded_section()
        super().undo()

    def redo(self) -> None:
        """Reveal a folded target before redoing a document edit."""
        self._prepare_edit_in_folded_section()
        super().redo()

    @staticmethod
    def _normalize_search_text(
        text: str,
        case_sensitive: bool,
        accent_sensitive: bool,
    ) -> tuple[str, list[tuple[int, int]]]:
        """Normalize text while preserving original character positions."""

        normalized_text = []
        position_map = []
        source_position = 0

        for character in text:
            # Decompose characters only when accent sensitivity is disabled.
            if accent_sensitive:
                normalized_character = character
            else:
                normalized_character = unicodedata.normalize(
                    "NFD",
                    character,
                )

                normalized_character = "".join(
                    char for char in normalized_character if unicodedata.category(char) != "Mn"
                )

            if not case_sensitive:
                normalized_character = normalized_character.casefold()

            # Preserve original UTF-16 positions used by QTextCursor.
            character_length = len(character.encode("utf-16-le")) // 2

            for normalized_char in normalized_character:
                normalized_text.append(normalized_char)
                position_map.append((source_position, source_position + character_length))

            source_position += character_length

        return "".join(normalized_text), position_map

    def set_current_line_color(self, color):
        """Update the current line highlight color"""

        self._current_line_background = QColor(color)
        self.highlight_current_line()

    def setPlaceholderText(self, text):
        """Store the empty-document placeholder text without duplicating Qt's native placeholder."""
        self._placeholder_text = text
        super().setPlaceholderText("")

    def placeholderText(self):
        """Return the custom placeholder text used by the editor."""
        return self._placeholder_text

    def set_placeholder_color(self, color):
        """Apply the placeholder text color for the empty editor state."""
        self._placeholder_color = QColor(color)
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(color))
        self.setPalette(palette)

    def _placeholder_rect(self):
        """Return the rectangle used to render the empty-document placeholder."""
        cursor = QTextCursor(self.document())
        cursor_rect = self.cursorRect(cursor)

        document_margin = int(self.document().documentMargin())
        left = self.contentsRect().left() + document_margin
        top = cursor_rect.top()
        width = max(0, self.viewport().width() - left)
        height = max(cursor_rect.height(), self.fontMetrics().height())

        return QRect(left, top, width, height)

    def paintEvent(self, event):
        """Render a single placeholder that scales with the editor font size."""
        if self.document().isEmpty() and self._placeholder_text:
            QPlainTextEdit.paintEvent(self, event)

            painter = QPainter(self.viewport())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(self._placeholder_color)
            painter.setFont(self.font())

            painter.drawText(
                self._placeholder_rect(),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                self._placeholder_text,
            )
            painter.end()
            return

        super().paintEvent(event)

    def highlight_current_line(self):
        """Refresh the current line and search highlights"""

        self._update_extra_selections()

    def _update_extra_selections(self):
        """Combine current line and search occurrence highlights"""

        if self.document().isEmpty():
            self.setExtraSelections([])
            return

        selections = []

        # Highlight the current editor line.
        line_selection = QTextEdit.ExtraSelection()
        line_selection.format.setBackground(self._current_line_background)
        line_selection.format.setProperty(
            QTextFormat.Property.FullWidthSelection,
            True,
        )

        line_selection.cursor = self.textCursor()
        line_selection.cursor.clearSelection()

        selections.append(line_selection)

        # Highlight all search occurrences when enabled.
        if self._highlight_all_matches:
            for start, end in self._search_matches:
                selection = QTextEdit.ExtraSelection()
                selection.format.setBackground(self._search_highlight_color)

                selection.cursor = QTextCursor(self.document())
                selection.cursor.setPosition(start)
                selection.cursor.setPosition(
                    end,
                    QTextCursor.MoveMode.KeepAnchor,
                )

                selections.append(selection)

        # Highlight the active occurrence with a distinct color.
        if self._current_match_index >= 0:
            start, end = self._search_matches[self._current_match_index]

            current_selection = QTextEdit.ExtraSelection()
            current_selection.format.setBackground(self._current_match_color)

            current_selection.cursor = QTextCursor(self.document())
            current_selection.cursor.setPosition(start)
            current_selection.cursor.setPosition(
                end,
                QTextCursor.MoveMode.KeepAnchor,
            )

            selections.append(current_selection)

        self.setExtraSelections(selections)

    def line_number_area_width(self):
        """Calculate the required width for line numbers."""
        digits = len(str(max(1, self.blockCount())))
        font_metrics = self.line_number_area.fontMetrics()
        digit_width = font_metrics.horizontalAdvance("9")

        return _FOLDING_INDICATOR_WIDTH + 12 + digit_width * digits

    def update_line_number_area_width(self, _block_count=0):
        """Reserve space for the line number area."""
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def update_line_number_area(self, rect, dy):
        """Update the gutter when the editor viewport changes."""
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(
                0,
                rect.y(),
                self.line_number_area.width(),
                rect.height(),
            )

        if rect.contains(self.viewport().rect()):
            self.update_line_number_area_width()

    def resizeEvent(self, event):
        """Position the gutter when the editor is resized."""
        super().resizeEvent(event)

        content_rect = self.contentsRect()

        self.line_number_area.setGeometry(
            QRect(
                content_rect.left(),
                content_rect.top(),
                self.line_number_area_width(),
                content_rect.height(),
            )
        )

    def line_number_area_paint_event(self, event):
        """Draw line numbers for all visible text blocks."""
        painter = QPainter(self.line_number_area)
        painter.setFont(self.line_number_area.font())

        font_metrics = painter.fontMetrics()

        painter.fillRect(event.rect(), self._gutter_background)

        block = self.firstVisibleBlock()
        block_number = block.blockNumber()

        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())

        bottom = top + round(self.blockBoundingRect(block).height())

        while block.isValid() and top <= event.rect().bottom():
            section = self._folding_sections_by_block.get(block_number)

            if block.isVisible() and bottom >= event.rect().top():
                line_number = str(block_number + 1)

                # Draw the line number with a highlighted background when selected.
                if block_number == self.textCursor().blockNumber():
                    painter.fillRect(
                        0,
                        top,
                        self.line_number_area.width(),
                        font_metrics.height(),
                        self._current_line_background,
                    )
                    painter.setPen(self._gutter_foreground)
                else:
                    painter.setPen(self._gutter_foreground)

                if section is not None and section.has_content:
                    center_x = _FOLDING_INDICATOR_WIDTH // 2
                    center_y = top + font_metrics.height() // 2
                    chevron_pen = QPen(self._gutter_foreground)
                    chevron_pen.setWidth(2)
                    painter.setPen(chevron_pen)

                    if section.collapsed:
                        painter.drawLine(
                            center_x - 2,
                            center_y - 4,
                            center_x + 2,
                            center_y,
                        )
                        painter.drawLine(
                            center_x + 2,
                            center_y,
                            center_x - 2,
                            center_y + 4,
                        )
                    else:
                        painter.drawLine(
                            center_x - 4,
                            center_y - 2,
                            center_x,
                            center_y + 2,
                        )
                        painter.drawLine(
                            center_x,
                            center_y + 2,
                            center_x + 4,
                            center_y - 2,
                        )

                painter.drawText(
                    _FOLDING_INDICATOR_WIDTH,
                    top,
                    self.line_number_area.width() - _FOLDING_INDICATOR_WIDTH - 6,
                    font_metrics.height(),
                    Qt.AlignmentFlag.AlignRight,
                    line_number,
                )

                separator_color = QColor(self._gutter_foreground)
                separator_color.setAlpha(170)
                painter.fillRect(
                    self.line_number_area.width() - 2,
                    top,
                    2,
                    font_metrics.height(),
                    separator_color,
                )

            if section is not None and section.collapsed and section.has_content:
                block_number = section.end_block_number
                block = self.document().findBlockByNumber(block_number)
                if not block.isValid():
                    break

                top = bottom
                bottom = top + round(self.blockBoundingRect(block).height())
                continue

            block = block.next()
            block_number += 1

            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())

    def set_line_number_colors(self, background, foreground):
        """Update the gutter colors according to the selected theme."""
        self._gutter_background = QColor(background)
        self._gutter_foreground = QColor(foreground)

        self.line_number_area.update()

    @staticmethod
    def _utf16_length(text: str) -> int:
        """Return the number of UTF-16 code units in a string."""
        return len(text.encode("utf-16-le")) // 2

    def _get_text_range(self, start: int, end: int) -> str:
        """Return the document text between two UTF-16 positions."""
        cursor = QTextCursor(self.document())
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)

        return cursor.selectedText().replace("\u2029", "\n")

    def _count_adjacent_markers(
        self,
        position: int,
        marker: str,
        direction: int,
    ) -> int:
        """Count consecutive Markdown markers adjacent to a position."""
        count = 0
        marker_length = self._utf16_length(marker)

        while True:
            if direction < 0:
                start = position - (count + 1) * marker_length
                end = position - count * marker_length
            else:
                start = position + count * marker_length
                end = start + marker_length

            if start < 0:
                break

            if self._get_text_range(start, end) != marker:
                break

            count += 1

        return count

    def _wrap_selection(self, prefix: str, suffix: str) -> None:
        """Toggle Markdown formatting while preserving other emphasis."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()

        if not cursor.hasSelection():
            start = cursor.position()
            cursor.insertText(f"{prefix}{suffix}")
            cursor.setPosition(start + self._utf16_length(prefix))
            self.setTextCursor(cursor)
            return

        start = cursor.selectionStart()
        end = cursor.selectionEnd()
        selected_text = self._get_text_range(start, end)

        marker = prefix
        marker_count = len(marker)
        prefix_length = self._utf16_length(prefix)
        suffix_length = self._utf16_length(suffix)

        # Remove delimiters included in the selection itself.
        if selected_text.startswith(prefix) and selected_text.endswith(suffix):
            content = selected_text[len(prefix) : len(selected_text) - len(suffix)]

            cursor.insertText(content)
            self._select_text(
                start,
                start + self._utf16_length(content),
            )
            return

        if marker == "*":
            # Count individual asterisks to distinguish combined formatting.
            left_count = self._count_adjacent_markers(start, "*", -1)
            right_count = self._count_adjacent_markers(end, "*", 1)

            is_formatted = left_count == right_count and left_count in {marker_count, 3}
        else:
            # Count complete strikethrough marker pairs.
            left_count = self._count_adjacent_markers(
                start,
                marker,
                -1,
            )
            right_count = self._count_adjacent_markers(
                end,
                marker,
                1,
            )

            is_formatted = left_count == right_count == 1

        if is_formatted:
            # Remove only the requested formatting markers.
            cursor.setPosition(start - prefix_length)
            cursor.setPosition(
                end + suffix_length,
                QTextCursor.MoveMode.KeepAnchor,
            )
            cursor.insertText(selected_text)

            self._select_text(
                start - prefix_length,
                start - prefix_length + self._utf16_length(selected_text),
            )
            return

        # Apply formatting while preserving existing delimiters.
        cursor.insertText(f"{prefix}{selected_text}{suffix}")

        self._select_text(
            start + prefix_length,
            start + prefix_length + self._utf16_length(selected_text),
        )

    def _has_exact_wrapping(
        self,
        start: int,
        end: int,
        prefix: str,
        suffix: str,
    ) -> bool:
        """Check whether the selection has exactly the requested delimiters."""
        prefix_length = self._utf16_length(prefix)
        suffix_length = self._utf16_length(suffix)

        if start < prefix_length:
            return False

        if self._get_text_range(start - prefix_length, start) != prefix:
            return False

        if self._get_text_range(end, end + suffix_length) != suffix:
            return False

        # Avoid confusing bold delimiters with italic delimiters.
        marker = prefix[-1]

        if start > prefix_length:
            if (
                self._get_text_range(
                    start - prefix_length - 1,
                    start - prefix_length,
                )
                == marker
            ):
                return False

        if (
            self._get_text_range(
                end + suffix_length,
                end + suffix_length + 1,
            )
            == marker
        ):
            return False

        return True

    def _select_text(self, start: int, end: int) -> None:
        """Select a document range using valid UTF-16 positions."""
        document_length = self._utf16_length(self.toPlainText())

        start = max(0, min(start, document_length))
        end = max(start, min(end, document_length))

        cursor = QTextCursor(self.document())
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)

        self.setTextCursor(cursor)

    def format_bold(self) -> None:
        """Apply Markdown bold formatting."""
        self._wrap_selection("**", "**")

    def format_italic(self) -> None:
        """Apply Markdown italic formatting."""
        self._wrap_selection("*", "*")

    def format_strikethrough(self) -> None:
        """Apply or remove Markdown strikethrough formatting."""
        self._wrap_selection("~~", "~~")

    def insert_link(self) -> None:
        """Insert a Markdown link with the text, URL, and hover title format."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()
        start = cursor.selectionStart()
        selected_text = cursor.selectedText().replace("\u2029", "\n")
        link_target = "url"
        hover_title = "title on hover"
        link_text = selected_text if cursor.hasSelection() else "text"
        complete_link = f'[{link_text}]({link_target} "{hover_title}")'

        if cursor.hasSelection():
            cursor.insertText(complete_link)

            url_start = start + self._utf16_length(f"[{link_text}](")
            url_end = url_start + self._utf16_length(link_target)

            cursor = QTextCursor(self.document())
            cursor.setPosition(url_start)
            cursor.setPosition(
                url_end,
                QTextCursor.MoveMode.KeepAnchor,
            )
        else:
            cursor.insertText(complete_link)

            cursor = QTextCursor(self.document())
            cursor.setPosition(start + 1)
            cursor.setPosition(
                start + 1 + self._utf16_length("text"),
                QTextCursor.MoveMode.KeepAnchor,
            )

        self.setTextCursor(cursor)

    def insert_line_break(self) -> None:
        """Insert a Markdown line break tag."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()
        cursor.insertText("<br>")

    def insert_hidden_comment(self) -> None:
        """Insert a Markdown hidden comment."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()
        cursor.insertText("[hidden comment]: #")

    def insert_blockquote(self) -> None:
        """Prefix the current selection or cursor with a Markdown blockquote."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()

        if cursor.hasSelection():
            selected_text = self._get_text_range(
                cursor.selectionStart(),
                cursor.selectionEnd(),
            )
            lines = [line.rstrip() for line in selected_text.splitlines()]
            if not lines:
                lines = [""]

            replacement = "\n".join(f"> {line}" if line else ">" for line in lines)
            cursor.insertText(replacement)
            return

        start = cursor.position()
        cursor.insertText("> ")

        new_cursor = QTextCursor(self.document())
        new_cursor.setPosition(start + self._utf16_length("> "))
        self.setTextCursor(new_cursor)

    def insert_inline_code(self) -> None:
        """Wrap the current selection or cursor with inline code markers."""
        self._wrap_selection("`", "`")

    def insert_horizontal_rule(self) -> None:
        """Insert a Markdown horizontal rule at the current cursor position."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()
        cursor.insertText("---")

    def insert_fenced_code_block(self) -> None:
        """Insert a Markdown fenced code block at the current cursor position."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()
        start = cursor.position()
        inserted = "```\n\n```"
        cursor.insertText(inserted)

        new_cursor = QTextCursor(self.document())
        new_cursor.setPosition(start + self._utf16_length("```\n"))
        self.setTextCursor(new_cursor)

    def set_heading_level(self, level: int) -> None:
        """Apply a Markdown heading level to the current line."""
        if not isinstance(level, int) or isinstance(level, bool):
            raise ValueError("Heading level must be an integer.")

        if not 1 <= level <= 6:
            raise ValueError("Heading level must be between 1 and 6.")

        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()
        block = cursor.block()
        block_text = block.text()
        original_position = cursor.positionInBlock()

        # Identify and remove an existing heading marker.
        match = re.match(r"^#{1,6}\s+", block_text)
        old_prefix_length = self._utf16_length(match.group()) if match else 0

        content = block_text[match.end() :] if match else block_text
        new_prefix = f"{'#' * level} "
        heading = f"{new_prefix}{content}"

        # Replace the entire current block.
        block_cursor = QTextCursor(block)
        block_cursor.movePosition(
            QTextCursor.MoveOperation.EndOfBlock,
            QTextCursor.MoveMode.KeepAnchor,
        )
        block_cursor.insertText(heading)

        # Preserve the cursor position relative to the heading content.
        content_position = max(
            0,
            original_position - old_prefix_length,
        )
        content_position = min(
            content_position,
            self._utf16_length(content),
        )

        new_position = block.position() + self._utf16_length(new_prefix) + content_position

        new_cursor = QTextCursor(self.document())
        new_cursor.setPosition(new_position)
        self.setTextCursor(new_cursor)

    def _normalize_list_item(self, line: str) -> str:
        """Remove an existing Markdown list marker from a line."""
        stripped = line.strip()
        if not stripped:
            return ""

        match = re.match(r"^(?:\d+[.)]|[*+-])\s*(?:\[[ xX]\]\s*)?(.*)$", stripped)
        if match:
            return match.group(1).strip()

        return stripped

    def insert_task_list(self) -> None:
        """Convert selected lines to task items or insert a prompted task list."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()

        if cursor.hasSelection():
            selected_text = self._get_text_range(
                cursor.selectionStart(),
                cursor.selectionEnd(),
            )
            lines = [line.rstrip() for line in selected_text.splitlines()]
            if lines and any(line.strip() for line in lines):
                normalized_lines = [
                    self._normalize_list_item(line) for line in lines if line.strip()
                ]
                cursor.insertText("\n".join(f"- [ ] {line}" for line in normalized_lines))
                return

        item_count, confirmed = QInputDialog.getInt(
            self,
            "Task List",
            "How many tasks should the list contain?",
            3,
            1,
            100,
            1,
        )

        if confirmed:
            self._insert_list_lines(item_count, lambda _index: "- [ ] ")

    def toggle_task_completion(self) -> None:
        """Toggle task completion on the current line or selected lines."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()
        start_block = self.document().findBlock(cursor.selectionStart())
        end_position = cursor.selectionEnd() if cursor.hasSelection() else cursor.position()
        end_block = self.document().findBlock(end_position)

        blocks = []
        block = start_block
        while block.isValid():
            blocks.append(block)
            if block == end_block:
                break
            block = block.next()

        transformed = []
        for block in blocks:
            line = block.text()
            task_match = re.match(
                r"^(\s*(?:[-+*]|\d+[.)])\s+)\[([ xX])\]\s*(.*)$",
                line,
            )
            if task_match:
                prefix, state, content = task_match.groups()
                marker = "[ ]" if state.lower() == "x" else "[x]"
                transformed.append(f"{prefix}{marker} {content}")
                continue

            list_match = re.match(r"^(\\s*(?:[-+*]|\\d+[.)])\\s+)(.*)$", line)
            if list_match:
                prefix, content = list_match.groups()
                transformed.append(f"{prefix}[x] {content}")
            else:
                plain_match = re.match(r"^(\s*)(.*)$", line)
                indent, content = plain_match.groups()
                transformed.append(f"{indent}- [x] {content}")

        if not transformed:
            return

        cursor.beginEditBlock()
        cursor.setPosition(start_block.position())
        cursor.setPosition(
            end_block.position() + end_block.length() - 1,
            QTextCursor.MoveMode.KeepAnchor,
        )
        cursor.insertText("\n".join(transformed))
        cursor.endEditBlock()

    def insert_ordered_list(self) -> None:
        """Insert or reformat a numbered Markdown list from the selection or prompt."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()

        if cursor.hasSelection():
            selected_text = self._get_text_range(
                cursor.selectionStart(),
                cursor.selectionEnd(),
            )
            lines = [line.rstrip() for line in selected_text.splitlines()]
            if lines and any(line.strip() for line in lines):
                normalized_lines = [
                    self._normalize_list_item(line) for line in lines if line.strip()
                ]
                if normalized_lines:
                    replacement = "\n".join(
                        f"{index}. {line}" for index, line in enumerate(normalized_lines, start=1)
                    )
                    cursor.insertText(replacement)
                    return

        item_count, confirmed = QInputDialog.getInt(
            self,
            "Ordered List",
            "How many items should the list contain?",
            3,
            1,
            100,
            1,
        )

        if not confirmed:
            return

        self._insert_list_lines(item_count, lambda index: f"{index}. ")

    def insert_unordered_list(self) -> None:
        """Insert or strip list formatting from the selection or prompt."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()

        if cursor.hasSelection():
            selected_text = self._get_text_range(
                cursor.selectionStart(),
                cursor.selectionEnd(),
            )
            lines = [line.rstrip() for line in selected_text.splitlines()]
            if lines and any(line.strip() for line in lines):
                normalized_lines = [
                    self._normalize_list_item(line) for line in lines if line.strip()
                ]
                if normalized_lines:
                    replacement = "\n".join(f"- {line}" for line in normalized_lines)
                    cursor.insertText(replacement)
                    return

        item_count, confirmed = QInputDialog.getInt(
            self,
            "Unordered List",
            "How many items?",
            3,
            1,
            100,
            1,
        )

        if not confirmed:
            return

        self._insert_list_lines(item_count, lambda _index: "- ")

    def _insert_list_lines(
        self,
        item_count: int,
        formatter: callable,
    ) -> None:
        """Insert a list using the current line content when present."""
        self._prepare_edit_in_folded_section()
        cursor = self.textCursor()
        block = cursor.block()
        current_text = block.text().strip()

        if current_text:
            replacement = "\n".join(
                f"{formatter(index)}{current_text}" if index == 1 else f"{formatter(index)}"
                for index in range(1, item_count + 1)
            )

            block_cursor = QTextCursor(block)
            block_cursor.movePosition(
                QTextCursor.MoveOperation.EndOfBlock,
                QTextCursor.MoveMode.KeepAnchor,
            )
            block_cursor.insertText(replacement)
            return

        cursor.insertText("\n".join(f"{formatter(index)}" for index in range(1, item_count + 1)))

    @property
    def font_size(self) -> int:
        """Return the current editor font size."""
        return self._current_font_size

    def set_font_size(self, size: int) -> None:
        """Set the editor font size."""
        if not isinstance(size, int) or isinstance(size, bool):
            raise ValueError("Font size must be an integer.")

        self._set_font_size(size)

    def set_font_family(self, family: str) -> None:
        """Change the editor font family while preserving its current size."""
        font = self.font()
        font.setFamily(family)
        self.setFont(font)
        self.document().setDefaultFont(font)
        self.line_number_area.update_font()
        self.update_line_number_area_width()
        self.line_number_area.update()

    def increase_font_size(self):
        """Increase the editor font size."""
        new_size = min(
            self._current_font_size + self.FONT_SIZE_STEP,
            self.MAX_FONT_SIZE,
        )
        self._set_font_size(new_size)

    def decrease_font_size(self):
        """Decrease the editor font size."""
        new_size = max(
            self._current_font_size - self.FONT_SIZE_STEP,
            self.MIN_FONT_SIZE,
        )
        self._set_font_size(new_size)

    def reset_font_size(self):
        """Restore the default editor font size."""
        self._set_font_size(self._default_font_size)

    def _set_font_size(self, size):
        """Apply a font size and update the line number area."""
        self._current_font_size = max(
            self.MIN_FONT_SIZE,
            min(size, self.MAX_FONT_SIZE),
        )

        font = self.font()
        font.setPointSize(round(self._current_font_size))

        self.setFont(font)
        self.document().setDefaultFont(font)

        # Synchronize the gutter font with the editor.
        self.line_number_area.update_font()

        # Recalculate the gutter dimensions.
        self.update_line_number_area_width()
        self.line_number_area.update()

    @property
    def word_wrap_enabled(self) -> bool:
        """Return whether automatic line wrapping is enabled."""
        return self.lineWrapMode() == QPlainTextEdit.LineWrapMode.WidgetWidth

    def set_word_wrap_enabled(self, enabled: bool) -> None:
        """Enable or disable automatic line wrapping."""
        self.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth
            if enabled
            else QPlainTextEdit.LineWrapMode.NoWrap
        )

        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Handle keyboard input and standardize manual line breaks."""
        modifiers = event.modifiers()

        if self._is_editing_key(event):
            self._prepare_edit_in_folded_section()

        # Handle indentation shortcuts.
        if event.key() == Qt.Key.Key_Tab and modifiers == Qt.KeyboardModifier.NoModifier:
            self.indent_selection()
            event.accept()
            return

        if event.key() == Qt.Key.Key_Backtab or (
            event.key() == Qt.Key.Key_Tab and modifiers == Qt.KeyboardModifier.ShiftModifier
        ):
            self.unindent_selection()
            event.accept()
            return

        # Preserve the existing Shift+Enter behavior.
        if (
            event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and modifiers == Qt.KeyboardModifier.ShiftModifier
        ):
            cursor = self.textCursor()
            cursor.insertBlock()
            self.setTextCursor(cursor)
            event.accept()
            return

        # Continue Markdown lists when Enter is pressed without modifiers.
        if (
            event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and modifiers == Qt.KeyboardModifier.NoModifier
        ):
            if self._handle_smart_list_return():
                event.accept()
                return

        super().keyPressEvent(event)

    def _handle_smart_list_return(self) -> bool:
        """Continue Markdown list items or exit an empty list item."""
        cursor = self.textCursor()
        block = cursor.block()
        line = block.text()

        # Only handle single-line cursor positions; multiline selections use Qt behavior.
        if cursor.hasSelection() and (
            self.document().findBlock(cursor.selectionStart())
            != self.document().findBlock(cursor.selectionEnd())
        ):
            return False

        match = re.match(r"^(\s*)([-+*]|\d+[.)])(\s+(?:\[[ xX]\]\s*)?)", line)
        if not match:
            return False

        indent, marker, task_prefix = match.groups()
        content_start = match.end()
        content = line[content_start:]

        # A marker-only item is cleared to terminate the list.
        if not content.strip():
            block_cursor = QTextCursor(block)
            block_cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            block_cursor.movePosition(
                QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
            )
            block_cursor.removeSelectedText()
            self.setTextCursor(block_cursor)
            return True

        if marker[0].isdigit():
            number_match = re.match(r"(\d+)([.)])", marker)
            next_marker = f"{int(number_match.group(1)) + 1}{number_match.group(2)}"
        else:
            next_marker = marker

        # Reset task checkboxes for the newly created item.
        next_task_prefix = " [ ] " if task_prefix and re.search(r"\[[ xX]\]", task_prefix) else " "
        prefix = f"{indent}{next_marker}{next_task_prefix}"

        cursor.insertBlock()
        cursor.insertText(prefix)
        self.setTextCursor(cursor)
        return True
