import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor

from markdown_editor.code_editor import CodeEditor


@pytest.fixture
def editor(qtbot):
    """Create an editor widget for smart-list behavior tests."""
    widget = CodeEditor()
    qtbot.addWidget(widget)
    widget.show()
    return widget


@pytest.mark.parametrize("marker", ["-", "*", "+"])
def test_enter_continues_unordered_list(editor, qtbot, marker):
    """Continue unordered lists using the same bullet marker."""
    editor.setPlainText(f"{marker} First item")
    editor.moveCursor(QTextCursor.MoveOperation.End)

    qtbot.keyClick(editor, Qt.Key.Key_Return)

    assert editor.toPlainText() == f"{marker} First item\n{marker} "


def test_enter_increments_ordered_list_number(editor, qtbot):
    """Increment ordered-list numbering after Enter."""
    editor.setPlainText("4. First item")
    editor.moveCursor(QTextCursor.MoveOperation.End)

    qtbot.keyClick(editor, Qt.Key.Key_Return)

    assert editor.toPlainText() == "4. First item\n5. "


@pytest.mark.parametrize("marker", ["1.", "1)"])
def test_enter_preserves_ordered_list_delimiter(editor, qtbot, marker):
    """Keep the ordered-list delimiter style when numbering continues."""
    editor.setPlainText(f"{marker} First")
    editor.moveCursor(QTextCursor.MoveOperation.End)

    qtbot.keyClick(editor, Qt.Key.Key_Return)

    assert editor.toPlainText() == f"{marker} First\n2{marker[-1]} "


def test_enter_continues_nested_list_with_indentation(editor, qtbot):
    """Retain leading indentation when continuing a nested list."""
    editor.setPlainText("  - Nested item")
    editor.moveCursor(QTextCursor.MoveOperation.End)

    qtbot.keyClick(editor, Qt.Key.Key_Return)

    assert editor.toPlainText() == "  - Nested item\n  - "


def test_enter_continues_task_list_with_unchecked_item(editor, qtbot):
    """Create a fresh unchecked task item after a completed task."""
    editor.setPlainText("- [x] Completed task")
    editor.moveCursor(QTextCursor.MoveOperation.End)

    qtbot.keyClick(editor, Qt.Key.Key_Return)

    assert editor.toPlainText() == "- [x] Completed task\n- [ ] "


def test_enter_on_empty_list_item_exits_list(editor, qtbot):
    """Remove the empty list marker when Enter is pressed a second time."""
    editor.setPlainText("- ")
    editor.moveCursor(QTextCursor.MoveOperation.End)

    qtbot.keyClick(editor, Qt.Key.Key_Return)

    assert editor.toPlainText() == ""


def test_enter_on_empty_ordered_item_exits_list(editor, qtbot):
    """Remove the number marker from an empty ordered-list item."""
    editor.setPlainText("3. ")
    editor.moveCursor(QTextCursor.MoveOperation.End)

    qtbot.keyClick(editor, Qt.Key.Key_Return)

    assert editor.toPlainText() == ""


def test_enter_outside_list_uses_normal_newline(editor, qtbot):
    """Use normal newline behavior for paragraphs that are not list items."""
    editor.setPlainText("Plain paragraph")
    editor.moveCursor(QTextCursor.MoveOperation.End)

    qtbot.keyClick(editor, Qt.Key.Key_Return)

    assert editor.toPlainText() == "Plain paragraph\n"
