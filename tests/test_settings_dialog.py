from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QComboBox, QLineEdit, QSpinBox

from markdown_editor.font_manager import FontManager
from markdown_editor.settings_dialog import (
    EDITOR_DEFAULT_PLACEHOLDER,
    EDITOR_PLACEHOLDER_MAX_LENGTH,
    SettingsDialog,
)
from markdown_editor.settings_manager import SettingsManager
from markdown_editor.typography import (
    APPLICATION_FONT_FAMILY,
    EDITOR_DEFAULT_FONT_SIZE,
    EDITOR_FONT_FAMILY,
    EDITOR_MAX_FONT_SIZE,
    EDITOR_MIN_FONT_SIZE,
    PREVIEW_FONT_FAMILY,
)


def _create_settings_manager(tmp_path):
    """Create isolated settings for a test case."""
    return SettingsManager(QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))


def test_typography_page_exposes_font_selectors(qtbot, tmp_path):
    """Display independent selectors for application, editor, and preview fonts."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    assert isinstance(dialog.font_combos["application"], QComboBox)
    assert isinstance(dialog.font_combos["editor"], QComboBox)
    assert isinstance(dialog.font_combos["preview"], QComboBox)
    assert dialog.font_combos["application"].currentText() == APPLICATION_FONT_FAMILY
    assert dialog.font_combos["editor"].currentText() == EDITOR_FONT_FAMILY
    assert dialog.font_combos["preview"].currentText() == PREVIEW_FONT_FAMILY


def test_typography_selection_is_persisted(qtbot, tmp_path):
    """Persist a changed font family in the settings manager."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    dialog.font_combos["editor"].setCurrentText("Inter")

    assert settings.get("typography/editor_font", value_type=str) == "Inter"


def test_restore_default_fonts_resets_all_selectors(qtbot, tmp_path):
    """Restore the bundled font families and persist their selections."""
    settings = _create_settings_manager(tmp_path)
    settings.set("typography/application_font", "Inter")
    settings.set("typography/editor_font", "Inter")
    settings.set("typography/preview_font", "JetBrains Mono")
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    dialog._restore_default_fonts()

    assert dialog.font_combos["application"].currentText() == APPLICATION_FONT_FAMILY
    assert dialog.font_combos["editor"].currentText() == EDITOR_FONT_FAMILY
    assert dialog.font_combos["preview"].currentText() == PREVIEW_FONT_FAMILY


def test_theme_selection_emits_theme_changed_signal(qtbot, tmp_path):
    """Emit the internal theme name when the selected theme changes."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")

    dialog = SettingsDialog(
        settings,
        font_manager=manager,
        theme_names=("dark", "light"),
        current_theme="dark",
    )
    qtbot.addWidget(dialog)

    with qtbot.waitSignal(dialog.theme_changed, timeout=1000) as signal:
        dialog.theme_combo.setCurrentIndex(1)

    assert signal.args == ["light"]


def test_files_saving_page_exposes_autosave_controls(qtbot, tmp_path):
    """Expose automatic saving controls with the default settings."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    assert dialog.auto_save_checkbox.isChecked() is True
    assert (
        dialog.auto_save_interval_combo.currentData()
        == SettingsManager.DEFAULTS["autosave/interval"]
    )


def test_files_saving_page_loads_saved_preferences(qtbot, tmp_path):
    """Load saved automatic saving preferences."""
    settings = _create_settings_manager(tmp_path)
    settings.set("autosave/enabled", False)
    settings.set("autosave/interval", 30_000)

    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    assert dialog.auto_save_checkbox.isChecked() is False
    assert dialog.auto_save_interval_combo.currentData() == 30_000


def test_auto_save_enabled_changed_signal(qtbot, tmp_path):
    """Emit the new enabled state when the checkbox changes."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    with qtbot.waitSignal(dialog.auto_save_enabled_changed) as signal:
        dialog.auto_save_checkbox.setChecked(False)

    assert signal.args == [False]


def test_auto_save_interval_changed_signal(qtbot, tmp_path):
    """Emit the selected automatic saving interval."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    index = dialog.auto_save_interval_combo.findData(30_000)

    with qtbot.waitSignal(dialog.auto_save_interval_changed) as signal:
        dialog.auto_save_interval_combo.setCurrentIndex(index)

    assert signal.args == [30_000]


def test_editor_page_exposes_default_font_size_control(qtbot, tmp_path):
    """Expose the default editor font size control."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    assert isinstance(dialog.editor_font_size_spinbox, QSpinBox)
    assert dialog.editor_font_size_spinbox.value() == EDITOR_DEFAULT_FONT_SIZE
    assert dialog.editor_font_size_spinbox.minimum() == EDITOR_MIN_FONT_SIZE
    assert dialog.editor_font_size_spinbox.maximum() == EDITOR_MAX_FONT_SIZE


def test_editor_page_loads_saved_font_size(qtbot, tmp_path):
    """Load the saved default editor font size."""
    settings = _create_settings_manager(tmp_path)
    settings.set("editor/font_size", 18)

    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    assert dialog.editor_font_size_spinbox.value() == 18


def test_editor_font_size_changed_signal(qtbot, tmp_path):
    """Emit the new default editor font size."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    with qtbot.waitSignal(dialog.editor_default_font_size_changed) as signal:
        dialog.editor_font_size_spinbox.setValue(dialog.editor_font_size_spinbox.value() + 1)

    assert signal.args == [dialog.editor_font_size_spinbox.value()]


def test_editor_page_exposes_placeholder_input(qtbot, tmp_path):
    """Expose the editor placeholder input with its default value."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    assert isinstance(dialog.editor_placeholder_input, QLineEdit)
    assert dialog.editor_placeholder_input.text() == EDITOR_DEFAULT_PLACEHOLDER
    assert dialog.editor_placeholder_input.maxLength() == EDITOR_PLACEHOLDER_MAX_LENGTH


def test_editor_page_loads_saved_placeholder(qtbot, tmp_path):
    """Load the previously saved editor placeholder."""
    settings = _create_settings_manager(tmp_path)
    settings.set("editor/placeholder", "Write something...")
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    assert dialog.editor_placeholder_input.text() == "Write something..."


def test_editor_placeholder_input_enforces_maximum_length(qtbot, tmp_path):
    """Restrict the placeholder input to the configured maximum length."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    long_text = "a" * (EDITOR_PLACEHOLDER_MAX_LENGTH + 20)
    dialog.editor_placeholder_input.setText(long_text)

    assert len(dialog.editor_placeholder_input.text()) == EDITOR_PLACEHOLDER_MAX_LENGTH


def test_editor_placeholder_changed_signal(qtbot, tmp_path):
    """Emit the updated placeholder text when the input changes."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    new_placeholder = "Start writing..."

    with qtbot.waitSignal(dialog.editor_placeholder_changed) as signal:
        dialog.editor_placeholder_input.setText(new_placeholder)

    assert signal.args == [new_placeholder]


def test_editor_placeholder_accepts_empty_text(qtbot, tmp_path):
    """Allow an empty placeholder to disable the editor hint."""
    settings = _create_settings_manager(tmp_path)
    manager = FontManager(settings, tmp_path / "fonts")
    dialog = SettingsDialog(settings, font_manager=manager)
    qtbot.addWidget(dialog)

    dialog.editor_placeholder_input.clear()

    assert dialog.editor_placeholder_input.text() == ""
