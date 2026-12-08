"""Nothing personal ships: no home paths or private names in what this repo publishes.

The generic patterns live here. A private deny-list of names (not committed here) is read
from the file named by AI_PLUGINS_PRIVATE_DENYLIST; without it that part is skipped.
"""
from __future__ import annotations

import json
import os
import re
import unittest
from pathlib import Path

from sdlc_testlib import PLUGINS_DIR, REPO_ROOT

DENYLIST_ENV = "AI_PLUGINS_PRIVATE_DENYLIST"
GENERIC_PATTERN = re.compile(r"(?i)/home/|/Users/|~/repos|documents/work")
PERSONAL_JSON_KEYS = frozenset({"owner", "author", "developerName"})
SKIPPED_DIRS = frozenset({"__pycache__", ".git"})
THIS_FILE = Path(__file__).resolve()


def _is_published(path: Path) -> bool:
    return path.is_file() and not SKIPPED_DIRS & set(path.parts)


def _strip_personal(value):
    if isinstance(value, dict):
        return {k: _strip_personal(v) for k, v in value.items() if k not in PERSONAL_JSON_KEYS}
    if isinstance(value, list):
        return [_strip_personal(v) for v in value]
    return value


def _manifest_text(path: Path) -> str:
    return json.dumps(_strip_personal(json.loads(path.read_text())), indent=1)


def scanned_texts() -> dict[str, str]:
    """Relative path -> the text to scan, for everything this repo's new content publishes."""
    paths = [p for name in ("sdlc", "sdlc-codex") for p in (PLUGINS_DIR / name).rglob("*") if _is_published(p)]
    paths += [p for p in (REPO_ROOT / "tests").rglob("*") if _is_published(p) and p.resolve() != THIS_FILE]
    paths.append(REPO_ROOT / "README.md")
    json_paths = {REPO_ROOT / ".claude-plugin" / "marketplace.json",
                  REPO_ROOT / ".agents" / "plugins" / "marketplace.json"}
    texts = {}
    for path in paths:
        relative = path.relative_to(REPO_ROOT).as_posix()
        if path in json_paths or path.name == "plugin.json":
            texts[relative] = _manifest_text(path)
        else:
            texts[relative] = path.read_text(errors="ignore")
    for path in json_paths:
        texts[path.relative_to(REPO_ROOT).as_posix()] = _manifest_text(path)
    return texts


def matches(pattern: re.Pattern, texts: dict[str, str]) -> list[str]:
    return [f"{name}:{number}" for name, text in texts.items()
            for number, line in enumerate(text.splitlines(), 1) if pattern.search(line)]


class PrivacyTest(unittest.TestCase):
    def test_scan_covers_the_expected_files(self):
        names = set(scanned_texts())
        for expected in ("README.md", "plugins/sdlc/src/config.toml", "plugins/sdlc-codex/skills/cxo-sdlc/SKILL.md",
                         ".claude-plugin/marketplace.json", "plugins/sdlc/.claude-plugin/plugin.json"):
            self.assertIn(expected, names)

    def test_no_home_paths_or_work_folders(self):
        self.assertEqual(matches(GENERIC_PATTERN, scanned_texts()), [])

    def test_private_denylist(self):
        path = os.environ.get(DENYLIST_ENV)
        if not path:
            self.skipTest(f"{DENYLIST_ENV} is not set")
        lines = Path(path).expanduser().read_text().splitlines()
        patterns = [(number, line.strip()) for number, line in enumerate(lines, 1)
                    if line.strip() and not line.lstrip().startswith("#")]
        self.assertTrue(patterns, "the private deny-list has no patterns")
        texts = scanned_texts()
        for number, raw in patterns:
            # report where it matched and which list line, never the pattern itself
            found = matches(re.compile(raw, re.IGNORECASE), texts)
            self.assertEqual(found, [], f"deny-list line {number} matched")


if __name__ == "__main__":
    unittest.main()
