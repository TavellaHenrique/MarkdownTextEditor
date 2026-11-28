import pytest

from markdown_editor.markdown_parser import (
    DocumentHeading,
    MarkdownParser,
)


@pytest.fixture
def parser():
    """Provide a Markdown parser instance for each test."""
    return MarkdownParser()


def test_convert_heading_to_html(parser):
    """Verify that Markdown headings are converted to HTML."""
    result = parser.to_html("# Heading Test")

    assert "<h1>Heading Test</h1>" in result


def test_convert_bold_text_to_html(parser):
    """Verify that bold Markdown text is converted to HTML."""
    result = parser.to_html("**Important Text**")

    assert "<strong>Important Text</strong>" in result


def test_convert_italic_text_to_html(parser):
    """Verify that italic Markdown text is converted to HTML."""
    result = parser.to_html("*Italic Text*")

    assert "<em>Italic Text</em>" in result


def test_convert_strikethrough_text_to_html(parser):
    """Verify that Markdown strikethrough is rendered as HTML strikethrough."""
    result = parser.to_html("~~Deleted Text~~")

    assert "<s>Deleted Text</s>" in result


def test_convert_paragraph_to_html(parser):
    """Verify that paragraphs are converted to HTML."""
    result = parser.to_html("This is a paragraph.")

    assert "<p>This is a paragraph.</p>" in result


def test_convert_unordered_list_to_html(parser):
    """Verify that unordered lists are converted to HTML."""
    result = parser.to_html("- First item\n- Second item")

    assert "<ul>" in result
    assert "<li>First item</li>" in result
    assert "<li>Second item</li>" in result


def test_convert_ordered_list_to_html(parser):
    """Verify that ordered lists are converted to HTML."""
    result = parser.to_html("1. First item\n2. Second item")

    assert "<ol>" in result
    assert "<li>First item</li>" in result
    assert "<li>Second item</li>" in result


def test_convert_inline_code_to_html(parser):
    """Verify that inline code is converted to HTML."""
    result = parser.to_html("Use `print()` to display text.")

    assert "<code>print()</code>" in result


def test_convert_fenced_code_block_to_html(parser):
    """Verify that fenced code blocks are converted to HTML."""
    result = parser.to_html("```python\nprint('Hello')\n```")

    assert "<pre>" in result
    assert '<code class="language-python">' in result
    assert "print(" in result


def test_convert_link_to_html(parser):
    """Verify that Markdown links are converted to HTML."""
    result = parser.to_html("[OpenAI](https://openai.com)")

    assert '<a href="https://openai.com">OpenAI</a>' in result


def test_convert_empty_text_to_html(parser):
    """Verify that empty Markdown input returns an empty string."""
    result = parser.to_html("")

    assert result == ""


def test_extract_headings_from_document():
    """Test extracting headings with different levels."""
    parser = MarkdownParser()

    markdown_text = "# Introduction\n\nSome text.\n\n## Installation\n\n### Requirements\n"

    result = parser.extract_headings(markdown_text)

    assert result == [
        DocumentHeading(1, "Introduction", 1),
        DocumentHeading(2, "Installation", 5),
        DocumentHeading(3, "Requirements", 7),
    ]


def test_extract_headings_from_empty_document():
    """Test extracting headings from an empty document."""
    parser = MarkdownParser()

    assert parser.extract_headings("") == []


def test_extract_headings_ignores_code_blocks():
    """Test that headings inside code blocks are ignored."""
    parser = MarkdownParser()

    markdown_text = "# Real heading\n\n```markdown\n# Not a heading\n```\n"

    result = parser.extract_headings(markdown_text)

    assert result == [
        DocumentHeading(1, "Real heading", 1),
    ]


def test_extract_headings_preserves_inline_formatting():
    """Test extracting heading text containing inline formatting."""
    parser = MarkdownParser()

    result = parser.extract_headings("## **Important** topic")

    assert result == [
        DocumentHeading(2, "Important topic", 1),
    ]


@pytest.mark.parametrize(
    ("task_marker", "expected_symbol"),
    [("[ ]", "☐"), ("[x]", "☑"), ("[X]", "☑")],
)
def test_convert_task_list_to_checkbox_html(parser, task_marker, expected_symbol):
    """Render task markers as checkbox symbols with the correct completion state."""
    result = parser.to_html(f"- {task_marker} Task")

    expected_class = (
        "task-list-checkbox task-list-checkbox-checked"
        if expected_symbol == "☑"
        else "task-list-checkbox"
    )
    assert f'<span class="{expected_class}">{expected_symbol}</span>' in result
    assert 'class="task-list"' in result
    assert 'class="task-list-item"' in result
    assert "Task</li>" in result


def test_convert_nested_task_list_and_inline_formatting(parser):
    """Preserve nested task structure and inline formatting in preview."""
    result = parser.to_html("- [ ] **Parent**\n  - [x] *Nested*")

    assert result.count("☐") + result.count("☑") == 2
    assert "☐" in result
    assert "☑" in result
    assert "<strong>Parent</strong>" in result
    assert "<em>Nested</em>" in result
    assert result.count('<ul class="task-list">') == 2


def test_checkbox_marker_in_paragraph_is_not_rendered_as_task(parser):
    """Keep checkbox-like markers outside list items as ordinary paragraph text."""
    result = parser.to_html("[ ] This is ordinary paragraph text")

    assert "[ ] This is ordinary paragraph text" in result
    assert "task-list-checkbox" not in result


def test_render_empty_task_items(parser):
    """Render checkbox symbols for empty task list items."""
    result = parser.to_html("- [ ] \n- [x] ")

    assert '<span class="task-list-checkbox">☐</span>' in result
    assert '<span class="task-list-checkbox task-list-checkbox-checked">☑</span>' in result
