"""Shared helpers: paths and a loader for scripts whose file names aren't importable."""
from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGINS_DIR = REPO_ROOT / "plugins"
SDLC_ROOT = PLUGINS_DIR / "sdlc"
CXO_ROOT = PLUGINS_DIR / "sdlc-codex"
CXO_SKILL = CXO_ROOT / "skills" / "cxo-sdlc"
AGENT_NAMES = ("sdlc-designer", "design-reviewer", "implementer", "code-reviewer", "sdlc-tester")


def load_script(path: Path, name: str) -> ModuleType:
    """Import a script by path (registered in sys.modules so dataclasses work)."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def copy_plugins(destination: Path) -> Path:
    """Copy both plugins into destination/plugins and return that folder."""
    plugins = destination / "plugins"
    for name in ("sdlc", "sdlc-codex"):
        shutil.copytree(PLUGINS_DIR / name, plugins / name,
                        ignore=shutil.ignore_patterns("__pycache__"))
    return plugins
