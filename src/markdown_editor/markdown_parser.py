import re
from dataclasses import dataclass

from markdown_it import MarkdownIt
from markdown_it.token import Token


@dataclass(frozen=True, slots=True)
class DocumentHeading:
    """Represent a heading extracted from a Markdown document."""

    level: int
    title: str
    line_number: int


class MarkdownParser:
    """Convert Markdown text into HTML and extract document headings."""

    def __init__(self):
        """Initialize the Markdown parser."""
        self._parser = MarkdownIt("commonmark").enable("strikethrough")
        self._parser.core.ruler.after("inline", "task_lists", self._render_task_list_tokens)

    def _render_task_list_tokens(self, state) -> None:
        """Render task markers and assign classes to their owning nested lists."""
        tokens = state.tokens
        list_stack = []
        item_stack = []

        for token in tokens:
            if token.type in {"bullet_list_open", "ordered_list_open"}:
                list_stack.append(token)
            elif token.type in {"bullet_list_close", "ordered_list_close"}:
                if list_stack:
                    list_stack.pop()
            elif token.type == "list_item_open":
                item_stack.append(token)
            elif token.type == "list_item_close":
                if item_stack:
                    item_stack.pop()
            elif token.type != "inline" or not token.children:
                continue

            marker = re.match(r"^\[([ xX])\](?:\s+|$)", token.content)
            if marker is None or not item_stack or not list_stack:
                continue

            first_child = token.children[0]
            if first_child.type != "text" or not first_child.content.startswith(marker.group()):
                continue

            checked = marker.group(1).lower() == "x"
            checkbox_symbol = "☑" if checked else "☐"
            checkbox_class = "task-list-checkbox"
            if checked:
                checkbox_class += " task-list-checkbox-checked"

            checkbox = Token("html_inline", "", 0)
            checkbox.content = f'<span class="{checkbox_class}">{checkbox_symbol}</span>'
            first_child.content = first_child.content[marker.end() :]
            token.content = token.content[marker.end() :]
            token.children.insert(0, checkbox)

            item_stack[-1].attrJoin("class", "task-list-item")
            current_list = list_stack[-1]
            current_classes = (current_list.attrGet("class") or "").split()
            if "task-list" not in current_classes:
                current_list.attrJoin("class", "task-list")

    def to_html(self, markdown_text: str) -> str:
        """Convert Markdown text into HTML."""
        return self._parser.render(markdown_text)

    def extract_headings(self, markdown_text: str) -> list[DocumentHeading]:
        """Extract headings and their source line numbers."""
        tokens = self._parser.parse(markdown_text)
        headings = []

        for index, token in enumerate(tokens):
            if token.type != "heading_open":
                continue

            inline_token = tokens[index + 1]

            headings.append(
                DocumentHeading(
                    level=int(token.tag[1]),
                    title=self._extract_plain_text(inline_token),
                    line_number=token.map[0] + 1,
                )
            )

        return headings

    def _extract_plain_text(self, inline_token) -> str:
        """Extract plain text from an inline Markdown token."""
        if not inline_token.children:
            return inline_token.content

        return "".join(
            token.content
            for token in inline_token.children
            if token.type in {"text", "code_inline"}
        )
