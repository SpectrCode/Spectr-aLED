"""Config save/load (refactoring wave 1).

App-facing wrappers over settings.py, extracted from GPUCaptureApp:
save_config_default / load_config_default / save_config_as /
load_config_from.
"""

from core.dialogs import confirm, open_file_dialog
from core.settings import (
    CONFIG_FILE_PATH,
    load_settings_from_file,
    load_settings_json,
    save_settings_json,
    save_settings_to_file,
)


def save_config_default(app):
    """Save default config to app_config.json with dark confirmation dialog."""
    if not confirm(app.root, app.colors, "Save default config?"):
        return

    settings = app.get_all_settings()
    success = save_settings_to_file(settings, CONFIG_FILE_PATH)
    if success:
        print("[OK] Default config saved successfully")


def load_config_default(app):
    """Load default config from app_config.json"""
    settings = load_settings_from_file(CONFIG_FILE_PATH)
    app.apply_settings(settings)
    print("[OK] Default config loaded successfully")


def save_config_as(app):
    """Save config with file selection (topmost priority)"""
    filepath = open_file_dialog(
        app.root,
        "save",
        title="Save Config As",
        defaultextension=".json",
        filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        initialfile="config.json"
    )
    if not filepath:
        return
    settings = app.get_all_settings()
    success = save_settings_json(settings, filepath)
    if success:
        print(f"[OK] Config saved to: {filepath}")


def load_config_from(app):
    """Load config with file selection (topmost priority)"""
    filepath = open_file_dialog(
        app.root,
        "open",
        title="Load Config From",
        filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
    )
    if not filepath:
        return
    settings = load_settings_json(filepath)
    if settings:
        app.apply_settings(settings)
        print(f"[OK] Config loaded from: {filepath}")
