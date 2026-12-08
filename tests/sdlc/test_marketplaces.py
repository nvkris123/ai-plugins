"""Both marketplace files parse and point at real, consistent plugin manifests."""
from __future__ import annotations

import json
import unittest

from sdlc_testlib import REPO_ROOT

CLAUDE_MARKETPLACE = REPO_ROOT / ".claude-plugin" / "marketplace.json"
CODEX_MARKETPLACE = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"
CODEX_AUTHENTICATION = frozenset({"ON_INSTALL", "ON_USE"})
RELATIVE_PREFIX = "./"


def load(path):
    return json.loads(path.read_text())


class MarketplaceTest(unittest.TestCase):
    def test_claude_sources_have_a_claude_manifest(self):
        for entry in load(CLAUDE_MARKETPLACE)["plugins"]:
            self.assertTrue(entry["source"].startswith(RELATIVE_PREFIX), entry["name"])
            manifest = REPO_ROOT / entry["source"] / ".claude-plugin" / "plugin.json"
            self.assertEqual(load(manifest)["name"], entry["name"])

    def test_codex_sources_have_a_codex_manifest_and_valid_authentication(self):
        for entry in load(CODEX_MARKETPLACE)["plugins"]:
            self.assertIn(entry["policy"]["authentication"], CODEX_AUTHENTICATION, entry["name"])
            path = entry["source"]["path"]
            self.assertTrue(path.startswith(RELATIVE_PREFIX), entry["name"])
            manifest = REPO_ROOT / path / ".codex-plugin" / "plugin.json"
            self.assertEqual(load(manifest)["name"], entry["name"])

    def test_versions_match_across_a_plugins_manifests(self):
        for entry in load(CLAUDE_MARKETPLACE)["plugins"]:
            root = REPO_ROOT / entry["source"]
            versions = {load(p)["version"] for p in (root / ".claude-plugin" / "plugin.json",
                                                     root / ".codex-plugin" / "plugin.json") if p.is_file()}
            self.assertEqual(len(versions), 1, (entry["name"], versions))

    def test_sdlc_plugins_are_listed(self):
        names = {entry["name"] for entry in load(CLAUDE_MARKETPLACE)["plugins"]}
        self.assertTrue({"sdlc", "sdlc-codex"} <= names)
        codex_names = {entry["name"] for entry in load(CODEX_MARKETPLACE)["plugins"]}
        self.assertIn("sdlc", codex_names)
        self.assertNotIn("sdlc-codex", codex_names)  # Claude Code only


if __name__ == "__main__":
    unittest.main()
