import pytest
from PySide6.QtCore import QByteArray, QSettings

from markdown_editor.settings_manager import (
    DEFAULT_EDITOR_PLACEHOLDER,
    DEFAULT_IMPORTED_FONTS,
    SettingsManager,
)
from markdown_editor.typography import (
    APPLICATION_FONT_FAMILY,
    EDITOR_DEFAULT_FONT_SIZE,
    EDITOR_FONT_FAMILY,
    PREVIEW_FONT_FAMILY,
)


@pytest.fixture
def settings_manager(tmp_path):
    """Create a settings manager using temporary storage."""
    settings = QSettings(
        str(tmp_path / "settings.ini"),
        QSettings.Format.IniFormat,
    )

    return SettingsManager(settings)


def test_get_default_values(settings_manager):
    """Verify that default values are returned."""
    assert settings_manager.get("appearance/theme") == "dark"
    assert settings_manager.get("editor/font_size") == EDITOR_DEFAULT_FONT_SIZE == 11
    assert settings_manager.get("preview/visible") is True
    assert settings_manager.get("typography/application_font") == APPLICATION_FONT_FAMILY
    assert settings_manager.get("typography/editor_font") == EDITOR_FONT_FAMILY
    assert settings_manager.get("typography/preview_font") == PREVIEW_FONT_FAMILY
    assert settings_manager.get("editor/placeholder") == DEFAULT_EDITOR_PLACEHOLDER
    assert settings_manager.get("typography/imported_fonts", value_type=list) == []
    assert settings_manager.get("window/geometry", value_type=QByteArray) == QByteArray()
    assert settings_manager.DEFAULTS["typography/imported_fonts"] == DEFAULT_IMPORTED_FONTS


def test_set_and_get_value(settings_manager):
    """Verify that settings can be stored and retrieved."""
    settings_manager.set("appearance/theme", "light")

    assert settings_manager.get("appearance/theme") == "light"


def test_get_value_with_explicit_type(settings_manager):
    """Verify that values can be retrieved with a specific type."""
    settings_manager.set("editor/font_size", "18")

    assert (
        settings_manager.get(
            "editor/font_size",
            value_type=int,
        )
        == 18
    )


def test_explicit_default_is_used_only_when_setting_is_missing(settings_manager):
    """Keep explicit defaults as fallbacks without overriding saved values."""
    assert settings_manager.get("editor/font_size", 13, int) == 13

    settings_manager.set("editor/font_size", 18)

    assert settings_manager.get("editor/font_size", 13, int) == 18


def test_contains_existing_setting(settings_manager):
    """Verify that existing settings can be detected."""
    settings_manager.set("appearance/theme", "light")

    assert settings_manager.contains("appearance/theme")


def test_remove_setting(settings_manager):
    """Verify that settings can be removed."""
    settings_manager.set("appearance/theme", "light")
    settings_manager.remove("appearance/theme")

    assert not settings_manager.contains("appearance/theme")
    assert settings_manager.get("appearance/theme") == "dark"


def test_settings_persistence(settings_manager):
    """Verify that settings survive manager recreation."""
    settings_manager.set("appearance/theme", "light")
    settings_manager.sync()

    new_manager = SettingsManager(settings_manager._settings)

    assert new_manager.get("appearance/theme") == "light"
