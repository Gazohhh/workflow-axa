"""What the tracker is told: the machine's tracking settings, the Clockify key and where its files live."""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType
from typing import Mapping
from urllib.parse import urlsplit

DEFAULT_CLOCKIFY_URL = "https://api.clockify.me/api/v1"


def settings_module() -> ModuleType:
    """settings.py, the one reader of the machine settings file, loaded from the workflow skill that ships with this
    hook (hooks/ and skills/ sit side by side in the package)."""
    name = "workflow_axa_settings"
    if name not in sys.modules:
        script = Path(__file__).resolve().parents[2] / "skills" / "workflow" / "scripts" / "settings.py"
        spec = importlib.util.spec_from_file_location(name, script)
        assert spec is not None and spec.loader is not None, script
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(name, None)
            raise
    return sys.modules[name]


class Config:
    """The tracker's inputs. The key is kept out of repr(), so a log line or a traceback never shows it."""

    def __init__(self, clockify: str, salt: str, parallel: str, folder_map: dict[str, str], default: str | None,
                 board: str | None, key: str, folder: Path, clockify_url: str, salt_url: str = "",
                 salt_token: str = "") -> None:
        self.clockify = clockify
        self.salt = salt
        self.parallel = parallel
        self.folder_map = folder_map
        self.default = default
        self.board = board
        self.folder = folder
        self.clockify_url = clockify_url
        self.salt_url = salt_url
        self._key = key
        self._salt_token = salt_token

    @property
    def key(self) -> str:
        return self._key

    @property
    def salt_token(self) -> str:
        return self._salt_token

    def connected(self) -> bool:
        return self.clockify != "off" or self.salt != "off"

    def __repr__(self) -> str:
        return (f"Config(clockify={self.clockify!r}, salt={self.salt!r}, parallel={self.parallel!r}, "
                f"projects={len(self.folder_map)}, folder={str(self.folder)!r})")


def clockify_url(env: Mapping[str, str]) -> str:
    """Clockify's address. A test may point WORKFLOW_AXA_CLOCKIFY_URL at a local fake server; any other address that
    is not https is ignored, so the key is never sent in clear text to a remote host."""
    given = env.get("WORKFLOW_AXA_CLOCKIFY_URL", "").strip().rstrip("/")
    parts = urlsplit(given)
    if parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1")):
        return given
    return DEFAULT_CLOCKIFY_URL


def salt_url(env: Mapping[str, str]) -> str:
    """Salt's MCP address from WORKFLOW_AXA_SALT_URL: https only, or a local address for a test, so the token is never
    sent in clear text to a remote host. Anything else counts as no address."""
    given = env.get("WORKFLOW_AXA_SALT_URL", "").strip()
    parts = urlsplit(given)
    if parts.scheme == "https" and parts.hostname:
        return given
    if parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost", "::1"):
        return given
    return ""


def load(env: Mapping[str, str] | None = None) -> Config:
    """The settings now on disk and the environment. Never raises: an unreadable file means nothing is connected.
    The state folder is the one hooks/approval.py protects: <machine folder>/tracker."""
    from lib import state as hook_state
    env = os.environ if env is None else env
    try:
        settings = settings_module()
        seen = settings.tracking(settings.settings_path())
    except Exception:
        seen = {"clockify": "off", "salt": "off", "parallel": "follow", "map": {}, "default": None, "board": None}
    return Config(seen["clockify"], seen["salt"], seen["parallel"], seen["map"], seen["default"], seen["board"],
                  env.get("CLOCKIFY_API_KEY", "").strip(), hook_state.axa_home() / "tracker", clockify_url(env),
                  salt_url(env), env.get("WORKFLOW_AXA_SALT_TOKEN", "").strip())
