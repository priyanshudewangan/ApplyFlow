"""
Centralized configuration loader.
Reads config.yaml once and provides typed access to all settings.
"""
import os
import yaml

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "config.yaml")


def _load_config() -> dict:
    """Load config.yaml and return as dict."""
    if not os.path.exists(CONFIG_PATH):
        raise FileNotFoundError(
            f"config.yaml not found at {CONFIG_PATH}. "
            "Please create it from config.yaml.example"
        )
    with open(CONFIG_PATH, "r") as f:
        return yaml.safe_load(f)


# Load once at import time
_config = _load_config()


def get(key_path: str, default=None):
    """
    Get a config value by dot-separated path.
    Example: get("llm.model") → "gemini-2.0-flash"
    """
    keys = key_path.split(".")
    value = _config
    for key in keys:
        if isinstance(value, dict) and key in value:
            value = value[key]
        else:
            return default
    return value


def get_path(key_path: str) -> str:
    """Get a config path value, resolved relative to project root."""
    relative = get(key_path, "")
    return os.path.join(BASE_DIR, relative)


def reload():
    """Reload config from disk."""
    global _config
    _config = _load_config()
