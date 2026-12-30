"""The build: generated files, model bumps, tier names, installs."""
from __future__ import annotations

import dataclasses
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sdlc_testlib import (AGENT_NAMES, CXO_SKILL, PLUGINS_DIR, SDLC_ROOT, copy_plugins,
                          load_script)

build = load_script(SDLC_ROOT / "scripts" / "sdlc_build.py", "sdlc_build_under_test")

HOST_NAMES = frozenset({"claude", "gemini", "codex", "antigravity"})
MIN_LABEL_WORD_LETTERS = 4
BLOCK_RE = re.compile(r"<!-- BEGIN GENERATED: (\w+).*?<!-- END GENERATED: \1 -->", re.DOTALL)
TOOLS_LINE = "tools: Read, Grep, Glob, Bash, Edit, Write, Monitor, TaskStop"
OLD_MARKER_LINE = "# Generated from implementer/claude-implementer.md by build-codex-agents.py; edit that file.\n"

IMPLEMENTER_PHRASES = ("each changed file", "pass/fail counts", "key error line",
                       "departures from the spec", "Don't paste full logs")
TESTER_PHRASES = ("which option (1, 2 or 3)", "pass/fail counts", "key error line")
SMALL_CONTEXT_PHRASES = ("Keep tool output small", "Batch independent lookups into one turn")
STANDARDS_USERS = frozenset(AGENT_NAMES)


_stdout_patch = mock.patch("sys.stdout", new_callable=io.StringIO)


def setUpModule():  # the build prints one line per file; keep the test output readable
    _stdout_patch.start()


def tearDownModule():
    _stdout_patch.stop()


def standards_signature() -> str:
    text = (SDLC_ROOT / "skills" / "sdlc" / "coding-standards.md").read_text()
    return text.strip().splitlines()[0]


def handwritten_files() -> list[Path]:
    files = sorted((SDLC_ROOT / "src" / "agents").glob("*.md"))
    files += [SDLC_ROOT / "skills" / "sdlc" / "coding-standards.md",
              SDLC_ROOT / "skills" / "sdlc" / "SKILL.md", CXO_SKILL / "SKILL.md",
              SDLC_ROOT / "README.md",
              PLUGINS_DIR.parent / "README.md"]
    return files


def words_to_avoid(cfg) -> set[str]:
    values: set[str] = set()
    for models in cfg.tiers.values():
        values |= {models.claude, models.codex, models.antigravity_label}
        for word in re.findall(rf"[A-Za-z]{{{MIN_LABEL_WORD_LETTERS},}}", models.antigravity_label):
            if word.lower() not in HOST_NAMES:
                values.add(word)
    return values


def whole_word(value: str) -> re.Pattern:
    return re.compile(rf"(?<!\w){re.escape(value)}(?!\w)", re.IGNORECASE)


class GeneratedFilesTest(unittest.TestCase):
    def test_committed_tree_has_nothing_stale(self):
        self.assertEqual(build.stale_outputs(PLUGINS_DIR), [])

    def test_check_command_exit_codes(self):
        self.assertEqual(build.main(["check"]), 0)
        with tempfile.TemporaryDirectory() as tmp:
            plugins = copy_plugins(Path(tmp))
            (plugins / "sdlc" / "agents" / "implementer.md").write_text("hand edited\n")
            self.assertEqual(build.main(["check", "--plugins-dir", str(plugins)]), 1)
            self.assertEqual(build.main(["build", "--plugins-dir", str(plugins)]), 0)
            self.assertEqual(build.main(["check", "--plugins-dir", str(plugins)]), 0)

    def test_build_needs_a_clone_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(build.main(["build", "--plugins-dir", tmp]), 2)

    def test_extra_file_in_generated_folder_is_stale_and_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugins = copy_plugins(Path(tmp))
            extra = plugins / "sdlc" / "codex" / "agents" / "old.toml"
            extra.write_text("x")
            self.assertEqual(build.stale_outputs(plugins), [extra])
            build.build(plugins)
            self.assertFalse(extra.exists())

    def test_claude_agents_have_expected_tools(self):
        for name in ("implementer", "sdlc-tester"):
            text = (SDLC_ROOT / "agents" / f"{name}.md").read_text()
            self.assertEqual(sum(line == TOOLS_LINE for line in text.splitlines()), 1, name)
        for name in ("design-reviewer", "code-reviewer"):
            self.assertIn("tools: Read, Grep, Glob, Bash\n", (SDLC_ROOT / "agents" / f"{name}.md").read_text())

    def test_skill_and_agent_frontmatter_values_have_no_colon_space_or_hash(self):
        files = [SDLC_ROOT / "skills" / "sdlc" / "SKILL.md", CXO_SKILL / "SKILL.md",
                 *sorted((SDLC_ROOT / "agents").glob("*.md"))]
        for path in files:
            front = path.read_text().split("\n---\n", 1)[0].splitlines()[1:]
            for line in front:
                if line.startswith("#"):
                    continue
                value = line.partition(":")[2].strip()
                for bad in build.YAML_UNSAFE_DESCRIPTION:
                    self.assertNotIn(bad, value, f"{path.name}: {line[:40]}")

    def test_claude_agents_carry_the_marker_in_frontmatter_not_the_body(self):
        for name in AGENT_NAMES:
            lines = (SDLC_ROOT / "agents" / f"{name}.md").read_text().splitlines()
            self.assertEqual(lines[:2], ["---", f"# {build.GENERATED_MARKER}"])
            self.assertEqual(sum(build.GENERATED_MARKER in line for line in lines), 1)

    def test_skill_table_names_the_plugin_prefix(self):
        skill = (SDLC_ROOT / "skills" / "sdlc" / "SKILL.md").read_text()
        for name in AGENT_NAMES:
            self.assertIn(f"`sdlc:{name}`", skill)

    def test_implementer_and_tester_tiers_and_high_effort(self):
        cfg = build.load_config(SDLC_ROOT / "src" / "config.toml")
        for name, codex_tier in (("implementer", build.Tier.STRONG), ("sdlc-tester", build.Tier.BALANCED)):
            with self.subTest(agent=name):
                role = build.tomllib.loads((SDLC_ROOT / "codex" / "agents" / f"{name}.toml").read_text())
                self.assertEqual(role["model"], cfg.tiers[codex_tier].codex)
                self.assertEqual(role["model_reasoning_effort"], "high")
            claude = (SDLC_ROOT / "agents" / f"{name}.md").read_text().split("---", 2)[1]
            self.assertIn(f"model: {cfg.tiers[build.Tier.BALANCED].claude}", claude.splitlines())
            self.assertIn("effort: high", claude.splitlines())

    def test_cxo_roles_exist_only_for_codex_seats(self):
        roles = {p.stem for p in (CXO_SKILL / "roles").glob("*.toml")}
        self.assertEqual(roles, {"sdlc-designer", "design-reviewer"})

    def test_main_session_claude_tier_overrides_only_claude(self):
        cfg = build.load_config(SDLC_ROOT / "src" / "config.toml")
        block = build.render_sdlc_block(dataclasses.replace(cfg, main_claude_tier=build.Tier.STRONG))
        self.assertIn(f"**Main session:** Claude Code `{cfg.tiers[build.Tier.STRONG].claude}`, "
                      f"Codex `{cfg.tiers[cfg.main_tier].codex}`", block)

    def test_agent_sources_keep_their_report_rules(self):
        implementer = (SDLC_ROOT / "src" / "agents" / "implementer.md").read_text()
        tester = (SDLC_ROOT / "src" / "agents" / "sdlc-tester.md").read_text()
        for phrase in IMPLEMENTER_PHRASES:
            self.assertIn(phrase, implementer)
        for phrase in TESTER_PHRASES:
            self.assertIn(phrase, tester)

    def test_every_agent_source_keeps_its_context_small(self):
        for name in AGENT_NAMES:
            source = (SDLC_ROOT / "src" / "agents" / f"{name}.md").read_text()
            for phrase in SMALL_CONTEXT_PHRASES:
                self.assertIn(phrase, source, name)


class StandardsTest(unittest.TestCase):
    def test_standards_appear_once_where_wanted_and_nowhere_else(self):
        signature = standards_signature()
        outputs = build.planned_outputs(PLUGINS_DIR)
        for path, text in outputs.items():
            if path.name.endswith("SKILL.md"):
                self.assertEqual(text.count(signature), 0, path)
                continue
            wanted = 1 if path.stem in STANDARDS_USERS else 0
            self.assertEqual(text.count(signature), wanted, path)

    def test_standards_in_three_hosts_for_each_user(self):
        for name in STANDARDS_USERS:
            for sub, suffix in (("agents", "md"), ("codex/agents", "toml"), ("antigravity/agents", "md")):
                text = (SDLC_ROOT / sub / f"{name}.{suffix}").read_text()
                self.assertEqual(text.count(standards_signature()), 1, (sub, name))

    def test_placeholder_errors(self):
        src = build.AgentSource("x", "d", None, "a\n{{coding-standards}}\n{{coding-standards}}\n", Path("x.md"))
        with self.assertRaises(ValueError):
            build.expand_standards(src, "S")
        src = build.AgentSource("x", "d", None, "a {{other}}\n", Path("x.md"))
        with self.assertRaises(ValueError):
            build.expand_standards(src, "S")


class ModelBumpTest(unittest.TestCase):
    def test_sentinels_reach_every_output_and_old_values_vanish(self):
        cfg = build.load_config(SDLC_ROOT / "src" / "config.toml")
        old = (cfg.tiers[build.Tier.STRONG].claude, cfg.tiers[build.Tier.STRONG].codex,
               cfg.tiers[build.Tier.BALANCED].antigravity_label, cfg.tiers[build.Tier.DESIGN].codex)
        with tempfile.TemporaryDirectory() as tmp:
            plugins = copy_plugins(Path(tmp))
            config = plugins / "sdlc" / "src" / "config.toml"
            text = config.read_text()
            for value, sentinel in zip(old, ("ZZCLAUDE", "ZZCODEX", "ZZLABEL", "ZZDESIGN")):
                self.assertIn(f'"{value}"', text)
                text = text.replace(f'"{value}"', f'"{sentinel}"')
            config.write_text(text)
            build.build(plugins)
            self.assertEqual(build.stale_outputs(plugins), [])
            self.assertIn("model: ZZCLAUDE", (plugins / "sdlc" / "agents" / "sdlc-designer.md").read_text())
            self.assertIn('model = "ZZCODEX"', (plugins / "sdlc" / "codex" / "agents" / "code-reviewer.toml").read_text())
            for folder in (plugins / "sdlc" / "codex", plugins / "sdlc" / "skills" / "cxo-sdlc"):
                roles = folder / ("agents" if folder.name == "codex" else "roles")
                for role in roles.glob("*.toml"):
                    expected = {"sdlc-designer": "ZZDESIGN", "design-reviewer": "ZZDESIGN",
                                "sdlc-tester": cfg.tiers[build.Tier.BALANCED].codex}.get(role.stem, "ZZCODEX")
                    self.assertEqual(build.tomllib.loads(role.read_text())["model"], expected, role)
            for block_file in (plugins / "sdlc" / "skills" / "sdlc" / "SKILL.md",
                               plugins / "sdlc" / "skills" / "cxo-sdlc" / "SKILL.md"):
                self.assertIn("ZZCLAUDE", block_file.read_text())
                self.assertIn("ZZDESIGN", block_file.read_text())
            self.assertIn("ZZCODEX", (plugins / "sdlc" / "skills" / "sdlc" / "SKILL.md").read_text())
            self.assertIn("ZZLABEL", (plugins / "sdlc" / "skills" / "sdlc" / "SKILL.md").read_text())
            for path in plugins.rglob("*"):
                if not path.is_file():
                    continue
                for value in old:
                    self.assertIsNone(whole_word(value).search(path.read_text()), (path, value))

    def test_no_tier_values_in_handwritten_text(self):
        cfg = build.load_config(SDLC_ROOT / "src" / "config.toml")
        for path in handwritten_files():
            text = BLOCK_RE.sub("", path.read_text())
            for value in words_to_avoid(cfg):
                self.assertIsNone(whole_word(value).search(text), f"{path.name}: {value}")


class ConfigErrorsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.plugins = copy_plugins(Path(self.tmp.name))
        self.config = self.plugins / "sdlc" / "src" / "config.toml"

    def snapshot(self) -> dict:
        return {p: p.read_bytes() for p in self.plugins.rglob("*") if p.is_file()}

    def assert_build_fails_and_writes_nothing(self, key: str):
        before = self.snapshot()
        with self.assertRaises(ValueError) as caught:
            build.build(self.plugins)
        self.assertIn(key, str(caught.exception))
        self.assertEqual(self.snapshot(), before)

    def test_unknown_tier_names_the_key(self):
        text = self.config.read_text().replace('\ntier = "strong"', '\ntier = "bogus"', 1)
        self.config.write_text(text)
        self.assert_build_fails_and_writes_nothing("agents.sdlc-designer")
        with self.assertRaisesRegex(ValueError, "tier = 'bogus'"):
            build.load_config(self.config)

    def test_unknown_effort_and_host(self):
        base = self.config.read_text()
        self.config.write_text(base.replace('effort = "high"', 'effort = "mellow"', 1))
        with self.assertRaisesRegex(ValueError, "effort"):
            build.load_config(self.config)
        self.config.write_text(base.replace('cxo_host = "codex"', 'cxo_host = "moon"', 1))
        with self.assertRaisesRegex(ValueError, "cxo_host"):
            build.load_config(self.config)

    def test_agent_missing_from_config_or_source(self):
        (self.plugins / "sdlc" / "src" / "agents" / "implementer.md").unlink()
        self.assert_build_fails_and_writes_nothing("implementer")

    def test_missing_or_duplicated_markers(self):
        skill = self.plugins / "sdlc" / "skills" / "sdlc" / "SKILL.md"
        text = skill.read_text()
        skill.write_text(text.replace("<!-- END GENERATED: agents -->", ""))
        self.assert_build_fails_and_writes_nothing("block 'agents'")
        skill.write_text(text + text[text.index("<!-- BEGIN"):text.index("<!-- END") + 40])
        self.assert_build_fails_and_writes_nothing("block 'agents'")

    def test_toml_literal_fence_in_source(self):
        source = self.plugins / "sdlc" / "src" / "agents" / "implementer.md"
        source.write_text(source.read_text() + "\n'''\n")
        self.assert_build_fails_and_writes_nothing("TOML literal")


class InstallCodexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.agents = self.home / "agents"

    def install(self, **kwargs):
        build.install_codex(SDLC_ROOT, self.home, kwargs.get("force", False), kwargs.get("refresh", False))

    def test_creates_the_directory_and_installs_all_roles(self):
        self.install()
        self.assertEqual({p.stem for p in self.agents.glob("*.toml")}, set(AGENT_NAMES))

    def test_refuses_an_unmarked_file_and_writes_nothing(self):
        self.agents.mkdir()
        mine = self.agents / "implementer.toml"
        mine.write_text("name = 'mine'\n")
        with self.assertRaises(build.InstallRefusedError):
            self.install()
        self.assertEqual(mine.read_text(), "name = 'mine'\n")
        self.assertFalse((self.agents / "sdlc-tester.toml").exists())

    def test_replaces_old_marker_files_without_force(self):
        self.agents.mkdir()
        old = self.agents / "implementer.toml"
        old.write_text(OLD_MARKER_LINE + "name = 'old'\n")
        self.install()
        self.assertIn(build.GENERATED_MARKER, old.read_text().splitlines()[0])

    def test_force_overwrites_and_symlink_becomes_a_file(self):
        self.agents.mkdir()
        mine = self.agents / "implementer.toml"
        mine.write_text("name = 'mine'\n")
        self.install(force=True)
        self.assertIn(build.GENERATED_MARKER, mine.read_text())
        target = self.home / "elsewhere.toml"
        target.write_text("keep\n")
        link = self.agents / "sdlc-tester.toml"
        link.unlink()
        link.symlink_to(target)
        self.install()
        self.assertFalse(link.is_symlink())
        self.assertEqual(target.read_text(), "keep\n")

    def test_refresh_failure_is_a_nonzero_exit_code(self):
        failed = mock.Mock(returncode=3)
        with mock.patch.object(build.shutil, "which", return_value="/bin/codex"), \
                mock.patch.object(build.subprocess, "run", return_value=failed) as run:
            self.assertEqual(build.install_codex(SDLC_ROOT, self.home, False, True), 3)
        self.assertEqual(run.call_args.args[0], ["codex", "plugin", "add", build.CODEX_PLUGIN_REF])
        self.assertEqual(run.call_args.kwargs["env"]["CODEX_HOME"], str(self.home))
        with mock.patch.object(build.shutil, "which", return_value="/bin/codex"), \
                mock.patch.object(build.subprocess, "run", return_value=mock.Mock(returncode=0)):
            self.assertEqual(build.install_codex(SDLC_ROOT, self.home, False, True), 0)

    def test_refresh_without_codex_on_path_is_not_an_error(self):
        with mock.patch.object(build.shutil, "which", return_value=None):
            self.install(refresh=True)
        self.assertTrue((self.agents / "implementer.toml").exists())


class InstallAntigravityTest(unittest.TestCase):
    def test_links_agents_and_skill_and_keeps_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "plugins" / "sdlc"
            (dest / "rules").mkdir(parents=True)
            (dest / "rules" / "AGENTS.md").write_text("mine\n")
            build.install_antigravity(SDLC_ROOT, dest)
            self.assertEqual((dest / "rules" / "AGENTS.md").read_text(), "mine\n")
            for name in AGENT_NAMES:
                self.assertEqual((dest / "agents" / f"{name}.md").resolve(),
                                 (SDLC_ROOT / "antigravity" / "agents" / f"{name}.md").resolve())
            self.assertEqual((dest / "skills" / "sdlc").resolve(), (SDLC_ROOT / "skills" / "sdlc").resolve())
            self.assertIn('"version": "1.0.0"', (dest / "plugin.json").read_text())


if __name__ == "__main__":
    unittest.main()
