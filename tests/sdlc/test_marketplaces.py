"""Both marketplace files parse and point at real, consistent plugin manifests."""
from __future__ import annotations

import json
import unittest

from sdlc_testlib import REPO_ROOT

CLAUDE_MARKETPLACE = REPO_ROOT / ".claude-plugin" / "marketplace.json"
CODEX_MARKETPLACE = REPO_ROOT / ".agents" / "plugins" / "marketplace.json"
CODEX_AUTHENTICATION = frozenset({"ON_INSTALL", "ON_USE"})
RELATIVE_PREFIX = "./"
SHARED_SKILLS = "./skills/"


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

    def test_sdlc_plugin_is_listed_in_both_marketplaces(self):
        for marketplace in (CLAUDE_MARKETPLACE, CODEX_MARKETPLACE):
            names = {entry["name"] for entry in load(marketplace)["plugins"]}
            self.assertIn("sdlc", names)

    def test_cxo_sdlc_is_hidden_from_codex_prompts(self):
        root = REPO_ROOT / "plugins" / "sdlc"
        self.assertEqual(load(root / ".codex-plugin" / "plugin.json")["skills"], SHARED_SKILLS)
        self.assertNotIn("skills", load(root / ".claude-plugin" / "plugin.json"))  # found by default
        policy = (root / "skills" / "cxo-sdlc" / "agents" / "openai.yaml").read_text()
        self.assertIn("allow_implicit_invocation: false", policy)  # Codex omits it from the prompt


if __name__ == "__main__":
    unittest.main()
