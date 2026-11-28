import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor

from markdown_editor.code_editor import CodeEditor


@pytest.fixture
def editor(qtbot):
    """Create an initialized editor for indentation tests."""
    widget = CodeEditor()
    qtbot.addWidget(widget)
    widget.show()
    return widget


def select_text(editor, start, end):
    """Select a document range using QTextCursor."""
    cursor = editor.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(cursor)


def test_default_tab_size_is_four(editor):
    """Verify that the default indentation size is four spaces."""
    assert editor.tab_size == 4


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (2, 2),
        (4, 4),
        (8, 8),
    ],
)
@pytest.mark.parametrize("size", range(1, 9))
def test_set_tab_size(editor, size):
    """Verify that all indentation sizes from one to eight are supported."""
    editor.set_tab_size(size)

    assert editor.tab_size == size


@pytest.mark.parametrize("size", [0, 9, -1, True, 4.0, "4"])
def test_set_tab_size_rejects_invalid_values(editor, size):
    """Verify that invalid indentation sizes raise ValueError."""
    with pytest.raises(ValueError):
        editor.set_tab_size(size)


def test_tab_inserts_spaces_at_cursor(editor, qtbot):
    """Verify that Tab inserts spaces at the cursor."""
    editor.setPlainText("HelloWorld")
    select_text(editor, 5, 5)

    qtbot.keyClick(editor, Qt.Key.Key_Tab)

    assert editor.toPlainText() == "Hello    World"
    assert editor.textCursor().position() == 9


@pytest.mark.parametrize("size", range(1, 9))
def test_tab_inserts_configured_number_of_spaces(editor, qtbot, size):
    """Verify that Tab inserts the configured number of spaces."""
    editor.set_tab_size(size)
    editor.setPlainText("Text")

    qtbot.keyClick(editor, Qt.Key.Key_Tab)

    assert editor.toPlainText() == " " * size + "Text"


def test_tab_does_not_insert_literal_tab_character(editor, qtbot):
    """Verify that Tab inserts spaces instead of a tab character."""
    editor.setPlainText("Text")

    qtbot.keyClick(editor, Qt.Key.Key_Tab)

    assert "\t" not in editor.toPlainText()
    assert editor.toPlainText() == "    Text"


def test_tab_indents_current_line_when_text_is_selected(editor, qtbot):
    """Verify that selecting text on a line indents the entire line."""
    editor.setPlainText("First line")
    select_text(editor, 2, 5)

    qtbot.keyClick(editor, Qt.Key.Key_Tab)

    assert editor.toPlainText() == "    First line"
    assert editor.textCursor().selectedText() == "rst"


def test_tab_indents_multiple_selected_lines(editor, qtbot):
    """Verify that Tab indents all selected lines."""
    text = "First line\nSecond line\nThird line"
    editor.setPlainText(text)
    select_text(editor, 0, len(text))

    qtbot.keyClick(editor, Qt.Key.Key_Tab)

    assert editor.toPlainText() == ("    First line\n    Second line\n    Third line")


def test_tab_preserves_selection_after_indentation(editor, qtbot):
    """Verify that the selected text remains selected after indentation."""
    editor.setPlainText("First line\nSecond line")
    select_text(editor, 0, len(editor.toPlainText()))

    qtbot.keyClick(editor, Qt.Key.Key_Tab)

    assert editor.textCursor().hasSelection()
    assert editor.textCursor().selectedText() == ("First line\u2029    Second line")


def test_tab_preserves_reverse_selection(editor, qtbot):
    """Verify that reverse selection direction is preserved after indentation."""
    editor.setPlainText("First line\nSecond line")

    cursor = editor.textCursor()
    cursor.setPosition(len(editor.toPlainText()))
    cursor.setPosition(0, QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(cursor)

    qtbot.keyClick(editor, Qt.Key.Key_Tab)

    cursor = editor.textCursor()

    assert cursor.anchor() > cursor.position()
    assert cursor.selectedText() == "First line\u2029    Second line"


def test_shift_tab_unindents_current_line(editor, qtbot):
    """Verify that Shift+Tab removes indentation from the current line."""
    editor.setPlainText("    First line")
    select_text(editor, 6, 6)

    qtbot.keyClick(
        editor,
        Qt.Key.Key_Tab,
        Qt.KeyboardModifier.ShiftModifier,
    )

    assert editor.toPlainText() == "First line"


def test_shift_tab_unindents_multiple_selected_lines(editor, qtbot):
    """Verify that Shift+Tab removes indentation from selected lines."""
    editor.setPlainText("    First\n    Second\n    Third")
    select_text(editor, 0, len(editor.toPlainText()))

    qtbot.keyClick(
        editor,
        Qt.Key.Key_Tab,
        Qt.KeyboardModifier.ShiftModifier,
    )

    assert editor.toPlainText() == "First\nSecond\nThird"


def test_shift_tab_removes_only_configured_indentation(editor, qtbot):
    """Verify that unindent removes no more than the configured number of spaces."""
    editor.set_tab_size(4)
    editor.setPlainText("        First")
    select_text(editor, 0, 0)

    qtbot.keyClick(
        editor,
        Qt.Key.Key_Tab,
        Qt.KeyboardModifier.ShiftModifier,
    )

    assert editor.toPlainText() == "    First"


def test_shift_tab_handles_partially_indented_lines(editor, qtbot):
    """Verify that unindent removes available spaces from each line."""
    editor.setPlainText("    First\n  Second\nThird")
    select_text(editor, 0, len(editor.toPlainText()))

    qtbot.keyClick(
        editor,
        Qt.Key.Key_Tab,
        Qt.KeyboardModifier.ShiftModifier,
    )

    assert editor.toPlainText() == "First\nSecond\nThird"


def test_shift_tab_does_not_remove_non_space_characters(editor, qtbot):
    """Verify that unindent does not remove tabs or other characters."""
    editor.setPlainText("\tFirst\nSecond")
    select_text(editor, 0, len(editor.toPlainText()))

    qtbot.keyClick(
        editor,
        Qt.Key.Key_Tab,
        Qt.KeyboardModifier.ShiftModifier,
    )

    assert editor.toPlainText() == "\tFirst\nSecond"


def test_shift_tab_handles_empty_lines(editor, qtbot):
    """Verify that unindent handles empty and whitespace-only lines."""
    editor.setPlainText("    First\n\n  \n    Last")
    select_text(editor, 0, len(editor.toPlainText()))

    qtbot.keyClick(
        editor,
        Qt.Key.Key_Tab,
        Qt.KeyboardModifier.ShiftModifier,
    )

    assert editor.toPlainText() == "First\n\n\nLast"


def test_tab_indentation_supports_undo_and_redo(editor, qtbot):
    """Verify that multi-line indentation is a single undoable operation."""
    original_text = "First\nSecond\nThird"
    editor.setPlainText(original_text)
    select_text(editor, 0, len(original_text))

    qtbot.keyClick(editor, Qt.Key.Key_Tab)

    indented_text = "    First\n    Second\n    Third"
    assert editor.toPlainText() == indented_text

    editor.undo()

    assert editor.toPlainText() == original_text

    editor.redo()

    assert editor.toPlainText() == indented_text


def test_shift_tab_unindentation_supports_undo_and_redo(editor, qtbot):
    """Verify that multi-line unindentation is a single undoable operation."""
    original_text = "    First\n    Second\n    Third"
    editor.setPlainText(original_text)
    select_text(editor, 0, len(original_text))

    qtbot.keyClick(
        editor,
        Qt.Key.Key_Tab,
        Qt.KeyboardModifier.ShiftModifier,
    )

    unindented_text = "First\nSecond\nThird"
    assert editor.toPlainText() == unindented_text

    editor.undo()

    assert editor.toPlainText() == original_text

    editor.redo()

    assert editor.toPlainText() == unindented_text


def test_backtab_unindents_selected_lines(editor, qtbot):
    """Verify that the Backtab key also performs unindentation."""
    editor.setPlainText("    First\n    Second")
    select_text(editor, 0, len(editor.toPlainText()))

    qtbot.keyClick(editor, Qt.Key.Key_Backtab)

    assert editor.toPlainText() == "First\nSecond"
