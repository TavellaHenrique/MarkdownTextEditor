import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication

from markdown_editor.code_editor import CodeEditor


def create_editor(qtbot, text):
    """Create an editor initialized with Markdown text."""
    editor = CodeEditor()
    qtbot.addWidget(editor)
    editor.setPlainText(text)

    return editor


def fold_section(editor, block_number):
    """Collapse the heading section at a zero-based block number."""
    section = editor._folding_sections_by_block[block_number]
    editor._set_section_collapsed(section, True)

    return section


def is_block_visible(editor, block_number):
    """Return whether a document block is visible in the editor."""
    return editor.document().findBlockByNumber(block_number).isVisible()


def test_folding_structure_recognizes_all_heading_levels_and_boundaries(qtbot):
    """Section ranges end at the next heading of an equal or higher level."""
    lines = [
        "# One",
        "One body",
        "## Two",
        "Two body",
        "### Three",
        "Three body",
        "#### Four",
        "Four body",
        "##### Five",
        "Five body",
        "###### Six",
        "Six body",
        "### Next three",
        "Next body",
        "## Next two",
        "Next two body",
        "# Last",
        "Last body",
    ]
    editor = create_editor(qtbot, "\n".join(lines))

    assert [section.level for section in editor._folding_sections] == [
        1,
        2,
        3,
        4,
        5,
        6,
        3,
        2,
        1,
    ]
    assert [section.end_block_number for section in editor._folding_sections] == [
        16,
        14,
        12,
        12,
        12,
        12,
        14,
        16,
        18,
    ]


def test_folding_structure_ignores_fenced_code_and_accepts_closing_hashes(qtbot):
    """Only real Markdown headings participate in folding."""
    text = (
        "# Real\n"
        "```markdown\n"
        "## Not a heading\n"
        "```\n"
        "## Closed heading ###\n"
        "Content\n"
        "~~~~\n"
        "# Still code\n"
        "~~~~\n"
        "### Last heading\n"
    )
    editor = create_editor(qtbot, text)

    assert [section.level for section in editor._folding_sections] == [1, 2, 3]
    assert [section.block_number for section in editor._folding_sections] == [0, 4, 9]


def test_documents_without_headings_and_non_foldable_sections_have_no_indicator(qtbot):
    """Plain text and headings with no following blocks cannot be folded."""
    editor = create_editor(qtbot, "Plain text\n# First\n# Last")

    assert len(editor._folding_sections) == 2
    assert not editor._folding_sections[0].has_content
    assert not editor._folding_sections[1].has_content


def test_collapse_and_expand_preserve_text_and_heading_visibility(qtbot):
    """Folding changes block visibility only."""
    text = "# Section\nFirst line\nSecond line\n# Next\nNext body"
    editor = create_editor(qtbot, text)

    section = fold_section(editor, 0)

    assert is_block_visible(editor, 0)
    assert not is_block_visible(editor, 1)
    assert not is_block_visible(editor, 2)
    assert editor.toPlainText() == text
    assert section.collapsed

    editor._set_section_collapsed(section, False)

    assert all(is_block_visible(editor, block) for block in range(editor.blockCount()))
    assert not section.collapsed
    assert editor.toPlainText() == text


def test_expanding_restores_wrapped_block_layout(qtbot):
    """Unfolding recalculates the natural wrapped line count."""
    editor = CodeEditor()
    qtbot.addWidget(editor)
    editor.resize(180, 160)
    editor.set_word_wrap_enabled(True)
    editor.setPlainText("# Section\n" + "Long wrapped content " * 30 + "\n# Next")
    editor.show()
    qtbot.wait(10)

    block = editor.document().findBlockByNumber(1)
    expanded_line_count = block.lineCount()
    section = editor._folding_sections_by_block[0]

    editor._set_section_collapsed(section, True)
    assert block.lineCount() == 0

    editor._set_section_collapsed(section, False)
    qtbot.wait(10)
    assert block.lineCount() == expanded_line_count


def test_nested_folding_preserves_subsection_state(qtbot):
    """Expanding a parent leaves independently collapsed subsections folded."""
    text = (
        "# Main\nMain body\n"
        "## Subsection A\nA body\n"
        "### Nested A.1\nNested body\n"
        "## Subsection B\nB body\n"
        "# Another\nAnother body"
    )
    editor = create_editor(qtbot, text)
    main_section = editor._folding_sections_by_block[0]
    subsection_a = editor._folding_sections_by_block[2]

    editor._set_section_collapsed(subsection_a, True)
    editor._set_section_collapsed(main_section, True)

    assert is_block_visible(editor, 0)
    assert all(not is_block_visible(editor, block) for block in range(1, 8))
    assert is_block_visible(editor, 8)

    editor._set_section_collapsed(main_section, False)

    assert is_block_visible(editor, 2)
    assert not is_block_visible(editor, 3)
    assert not is_block_visible(editor, 4)
    assert is_block_visible(editor, 6)
    assert is_block_visible(editor, 8)
    assert subsection_a.collapsed


def test_sections_can_be_collapsed_independently(qtbot):
    """Collapsing one section does not affect a separate section's visibility."""
    editor = create_editor(qtbot, "# First\nBody one\n# Second\nBody two")

    fold_section(editor, 0)

    assert not is_block_visible(editor, 1)
    assert is_block_visible(editor, 2)
    assert is_block_visible(editor, 3)


def test_collapsed_state_survives_insertions_before_the_heading(qtbot):
    """Block-attached state follows a heading when earlier lines are inserted."""
    editor = create_editor(qtbot, "# First\nBody\n## Target\nHidden")
    target = fold_section(editor, 2)
    cursor = QTextCursor(editor.document())
    cursor.insertText("Intro\n")

    updated_target = editor._folding_sections_by_block[3]

    assert updated_target.collapsed
    assert not is_block_visible(editor, 4)
    assert editor.toPlainText().startswith("Intro\n# First")
    assert target.collapsed


def test_deleting_a_folded_heading_restores_unowned_blocks(qtbot):
    """Removing a heading removes its indicator and does not leave hidden blocks."""
    editor = create_editor(qtbot, "# Section\nHidden\n# Next\nVisible")
    fold_section(editor, 0)
    heading = editor.document().findBlockByNumber(0)
    cursor = QTextCursor(heading)
    cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
    cursor.movePosition(
        QTextCursor.MoveOperation.NextBlock,
        QTextCursor.MoveMode.KeepAnchor,
    )
    cursor.removeSelectedText()

    assert [section.block_number for section in editor._folding_sections] == [1]
    assert all(is_block_visible(editor, block) for block in range(editor.blockCount()))


def test_replacing_document_clears_previous_folding(qtbot):
    """Loading new text does not retain hidden blocks from the previous document."""
    editor = create_editor(qtbot, "# Section\nHidden\n# Next")
    fold_section(editor, 0)

    editor.setPlainText("New document\nwith no headings")

    assert editor._folding_sections == []
    assert all(is_block_visible(editor, block) for block in range(editor.blockCount()))


def test_typing_on_a_collapsed_heading_expands_its_section(qtbot):
    """Typing into a folded heading reveals its section before changing it."""
    editor = create_editor(qtbot, "# Heading\nHidden text\n# Next\nVisible")
    section = fold_section(editor, 0)
    cursor = QTextCursor(editor.document())
    cursor.setPosition(2)
    editor.setTextCursor(cursor)

    qtbot.keyClicks(editor, "Updated ")

    assert not section.collapsed
    assert editor.toPlainText().startswith("# Updated Heading")
    assert is_block_visible(editor, 1)


@pytest.mark.parametrize(
    ("key", "position"),
    [(Qt.Key.Key_Backspace, 3), (Qt.Key.Key_Delete, 2)],
)
def test_delete_keys_on_a_collapsed_heading_expand_its_section(qtbot, key, position):
    """Backspace and Delete can edit a heading without leaving its body hidden."""
    editor = create_editor(qtbot, "# Heading\nHidden text\n# Next")
    section = fold_section(editor, 0)
    cursor = QTextCursor(editor.document())
    cursor.setPosition(position)
    editor.setTextCursor(cursor)

    qtbot.keyClick(editor, key)

    assert not section.collapsed
    assert is_block_visible(editor, 1)


def test_replacing_a_selected_heading_expands_its_section(qtbot):
    """Replacing selected heading text reveals its section before the edit."""
    editor = create_editor(qtbot, "# Heading\nHidden text\n# Next")
    section = fold_section(editor, 0)
    cursor = QTextCursor(editor.document())
    cursor.setPosition(2)
    cursor.setPosition(9, QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(cursor)

    qtbot.keyClicks(editor, "Renamed")

    assert not section.collapsed
    assert editor.toPlainText().startswith("# Renamed")
    assert is_block_visible(editor, 1)


def test_paste_into_a_collapsed_heading_expands_before_inserting(qtbot):
    """Pasted text can replace or extend a folded heading."""
    editor = create_editor(qtbot, "# Heading\nHidden text\n# Next")
    section = fold_section(editor, 0)
    cursor = QTextCursor(editor.document())
    cursor.setPosition(2)
    editor.setTextCursor(cursor)
    mime_data = QMimeData()
    mime_data.setText("Pasted ")

    editor.insertFromMimeData(mime_data)

    assert not section.collapsed
    assert editor.toPlainText().startswith("# Pasted Heading")
    assert is_block_visible(editor, 1)


def test_navigation_and_selection_reveal_hidden_content(qtbot):
    """Moving or selecting into a hidden block expands the containing section."""
    editor = create_editor(qtbot, "# Section\nHidden text\n# Next")
    section = fold_section(editor, 0)
    hidden_block = editor.document().findBlockByNumber(1)

    cursor = QTextCursor(editor.document())
    cursor.setPosition(hidden_block.position())
    editor.setTextCursor(cursor)

    assert not section.collapsed
    assert is_block_visible(editor, 1)

    fold_section(editor, 0)
    cursor.setPosition(0)
    cursor.setPosition(
        hidden_block.position() + hidden_block.length() - 1,
        QTextCursor.MoveMode.KeepAnchor,
    )
    editor.setTextCursor(cursor)

    assert not section.collapsed
    assert editor.textCursor().hasSelection()


def test_find_reveals_matches_inside_collapsed_sections(qtbot):
    """Find selects and reveals a match located in folded content."""
    editor = create_editor(qtbot, "# Section\nFind this text\n# Next")
    section = fold_section(editor, 0)

    assert editor.search_text("Find this") == 1
    assert not section.collapsed
    assert is_block_visible(editor, 1)
    assert editor.textCursor().selectedText() == "Find this"


def test_gutter_indicator_click_toggles_section(qtbot):
    """Clicking the chevron in the gutter changes folding state."""
    editor = create_editor(qtbot, "# Section\nHidden\n# Next")
    editor.resize(400, 200)
    editor.show()
    qtbot.wait(10)

    block = editor.document().findBlockByNumber(0)
    top = round(editor.blockBoundingGeometry(block).translated(editor.contentOffset()).top())
    point = QPoint(_indicator_center_x(), top + editor.fontMetrics().height() // 2)
    qtbot.mouseClick(editor.line_number_area, Qt.MouseButton.LeftButton, pos=point)

    assert editor._folding_sections_by_block[0].collapsed
    assert not is_block_visible(editor, 1)

    qtbot.mouseClick(editor.line_number_area, Qt.MouseButton.LeftButton, pos=point)

    assert not editor._folding_sections_by_block[0].collapsed
    assert is_block_visible(editor, 1)


def _indicator_center_x():
    """Return the horizontal center of the gutter indicator hit area."""
    return 9


def test_folding_preserves_clipboard_and_undo_redo_history(qtbot):
    """Visual folding neither changes clipboard text nor enters the undo stack."""
    editor = create_editor(qtbot, "# Section\nBody\n# Next")
    clipboard = QApplication.clipboard()
    clipboard.setText("clipboard")
    original_text = editor.toPlainText()
    cursor = QTextCursor(editor.document())
    cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
    cursor.insertText(" changed")
    editor.setTextCursor(cursor)
    initial_text = editor.toPlainText()
    editor.document().setModified(False)

    fold_section(editor, 0)

    assert clipboard.text() == "clipboard"
    assert not editor.document().isModified()
    editor.undo()
    assert editor.toPlainText() == original_text
    editor.redo()
    assert editor.toPlainText() == initial_text
