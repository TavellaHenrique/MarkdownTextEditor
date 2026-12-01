from typing import Any

from PySide6.QtCore import QByteArray, QSettings

DEFAULT_THEME = "dark"
DEFAULT_EDITOR_FONT_SIZE = 11
DEFAULT_EDITOR_INDENT_SIZE = 4
DEFAULT_EDITOR_PLACEHOLDER = "Out of words?"
DEFAULT_AUTO_SAVE_ENABLED = True
DEFAULT_AUTO_SAVE_INTERVAL = 60_000

DEFAULT_APPLICATION_FONT_FAMILY = "JetBrains Mono"
DEFAULT_EDITOR_FONT_FAMILY = "JetBrains Mono"
DEFAULT_PREVIEW_FONT_FAMILY = "Inter"

DEFAULT_WINDOW_GEOMETRY = QByteArray()
DEFAULT_MAIN_SPLITTER_STATE = QByteArray()
DEFAULT_PREVIEW_SPLITTER_STATE = QByteArray()
DEFAULT_IMPORTED_FONTS: list[str] = []

EDITOR_MIN_FONT_SIZE = 8
EDITOR_MAX_FONT_SIZE = 32
EDITOR_MIN_INDENT_SIZE = 1
EDITOR_MAX_INDENT_SIZE = 8


class SettingsManager:
    """Manage persistent application settings."""

    ORGANIZATION_NAME = "MarkdownTextEditor"
    APPLICATION_NAME = "MarkdownTextEditor"

    DEFAULTS: dict[str, Any] = {
        "appearance/theme": DEFAULT_THEME,
        "editor/font_size": DEFAULT_EDITOR_FONT_SIZE,
        "editor/word_wrap": False,
        "editor/indent_size": DEFAULT_EDITOR_INDENT_SIZE,
        "editor/placeholder": DEFAULT_EDITOR_PLACEHOLDER,
        "preview/visible": True,
        "outline/visible": True,
        "autosave/enabled": DEFAULT_AUTO_SAVE_ENABLED,
        "autosave/interval": DEFAULT_AUTO_SAVE_INTERVAL,
        "typography/application_font": DEFAULT_APPLICATION_FONT_FAMILY,
        "typography/editor_font": DEFAULT_EDITOR_FONT_FAMILY,
        "typography/preview_font": DEFAULT_PREVIEW_FONT_FAMILY,
        "typography/imported_fonts": DEFAULT_IMPORTED_FONTS,
        "window/geometry": DEFAULT_WINDOW_GEOMETRY,
        "window/main_splitter": DEFAULT_MAIN_SPLITTER_STATE,
        "window/preview_splitter": DEFAULT_PREVIEW_SPLITTER_STATE,
    }

    def __init__(self, settings: QSettings | None = None) -> None:
        """Initialize the settings manager."""
        self._settings = settings or QSettings(
            self.ORGANIZATION_NAME,
            self.APPLICATION_NAME,
        )

    def get(
        self,
        key: str,
        default: Any = None,
        value_type: type | None = None,
    ) -> Any:
        """Retrieve a setting, using its default value when necessary."""
        if default is None:
            default = self.DEFAULTS.get(key)

        if value_type is None:
            return self._settings.value(key, default)

        return self._settings.value(key, default, type=value_type)

    def set(self, key: str, value: Any) -> None:
        """Store a setting."""
        self._settings.setValue(key, value)

    def contains(self, key: str) -> bool:
        """Check whether a setting exists."""
        return self._settings.contains(key)

    def remove(self, key: str) -> None:
        """Remove a setting."""
        self._settings.remove(key)

    def sync(self) -> None:
        """Synchronize settings with persistent storage."""
        self._settings.sync()
