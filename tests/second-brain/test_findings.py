"""Exercise the public migration command against disposable brain roots."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PLUGIN = Path(__file__).resolve().parents[2] / "plugins/second-brain"
UPGRADE = PLUGIN / "scripts/upgrade_findings.py"
START = "<!-- second-brain:findings:start -->"
OLD = ("# Brain\n\nRead the pages, answer in layers with citations, "
       "offer to file the answer back as a page.\n\nUse the local save route.\n")


class FindingsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "brain"
        (self.root / "wiki").mkdir(parents=True)
        (self.root / "wiki/index.md").write_text("Catalog")
        self.claude = self.root / "CLAUDE.md"
        self.codex = self.root / "AGENTS.md"
        self.claude.write_text(OLD)

    def run_tool(self, *args, status=0):
        result = subprocess.run([sys.executable, str(UPGRADE), str(self.root), *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result

    def test_preview_apply_verify_and_reapply(self):
        self.assertIn(START, self.run_tool("--both").stdout)
        self.run_tool("--both", "--check", status=1)
        self.assertEqual(self.claude.read_text(), OLD)
        self.assertFalse(self.codex.exists())
        self.run_tool("--apply", "--both")
        self.assertTrue(self.codex.is_symlink())
        self.assertEqual(self.codex.resolve(), self.claude)
        result = self.claude.read_text()
        self.assertEqual(result.count(START), 1)
        self.assertNotIn("offer to file", result)
        self.assertIn("Use the local save route.", result)
        self.assertIn("without a separate", result)
        self.run_tool("--check", "--both")
        self.run_tool("--apply", "--both")
        self.assertEqual(result, self.codex.read_text())
        self.assertEqual((self.root / "wiki/index.md").read_text(), "Catalog")

    def test_independent_files_and_codex_only(self):
        self.codex.write_bytes(b"# Codex\r\n6. If the answer is worth keeping, offer to file it as a page; "
                               b"do not pre-write it into the chat reply. Use the wiki-researcher.\r\n")
        self.run_tool("--apply")
        self.assertIn(START, self.claude.read_text())
        self.assertIn(START, self.codex.read_text())
        self.assertIn("Use the wiki-researcher.", self.codex.read_text())
        self.assertNotIn(b"\n", self.codex.read_bytes().replace(b"\r\n", b""))
        self.claude.unlink()
        self.run_tool("--check")
        self.run_tool("--apply")
        self.assertFalse(self.claude.exists())
        self.run_tool("--both", "--check", status=1)

    def test_long_manual_and_format_variants(self):
        self.claude.write_text("# Brain\n" + "A" * 33000 + "\n"
            "6. **If the answer is worth keeping, offer to file it as a page.** "
            "Don't pre-write the page into the reply.\n"
            "Rules (layers, citations, tables, offering to file a page) for chat.\n"
            "Offer to file a page rather than pre-writing one into the reply.\n")
        self.codex.symlink_to("CLAUDE.md")
        self.assertIn("32 KiB", self.run_tool("--apply").stderr)
        self.assertTrue(self.codex.is_symlink())
        self.assertIn(START, self.codex.read_text()[:100])
        self.assertNotIn("offer", self.codex.read_text().lower())

    def test_review_before_any_writes(self):
        for text in ("Ask before saving from this restricted source.", START,
                     "A finding does not need a separate save request."):
            with self.subTest(text=text):
                self.codex.write_text(text)
                self.run_tool("--apply", status=2)
                self.assertEqual(self.claude.read_text(), OLD)
                self.assertEqual(self.codex.read_text(), text)

    def test_external_links_and_overrides(self):
        other = self.root.parent / "outside.md"
        other.write_text(OLD)
        self.codex.symlink_to(other)
        self.run_tool("--apply", status=2)
        self.assertEqual(other.read_text(), OLD)
        self.codex.unlink()
        (self.root / "AGENTS.override.md").write_text("Read only")
        self.run_tool("--apply", status=2)
        self.assertEqual(self.claude.read_text(), OLD)

    def test_shared_instructions(self):
        setup = (PLUGIN / "second-brain-setup-instructions.md").read_text()
        query = (PLUGIN / "skills/query/SKILL.md").read_text()
        for text in (setup, query):
            self.assertNotIn("offer to file", text.lower())
            self.assertNotIn("ask before writing", text.lower())
            self.assertIn("wiki/log.md", text)
            self.assertIn("wiki/index.md", text)
            self.assertIn("no-save", text)
        self.assertIn("whenever a conversation, query or", setup.lower())
        self.assertIn("without waiting for a separate request", query)
        self.assertIn("S6", (PLUGIN / "skills/lint/SKILL.md").read_text())
