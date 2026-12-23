"""codex-role.py: bundled roles, effort override, sandboxes, resume."""
from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from sdlc_testlib import CXO_SKILL, load_script

role_script = load_script(CXO_SKILL / "scripts" / "codex-role.py", "codex_role_under_test")


class CodexRoleTest(unittest.TestCase):
    def test_bundled_roles_are_the_default(self):
        self.assertEqual(role_script.DEFAULT_ROLES_DIR.resolve(), (CXO_SKILL / "roles").resolve())
        role = role_script.load_role(role_script.DEFAULT_ROLES_DIR, "sdlc-designer")
        self.assertEqual((role.name, role.effort), ("sdlc-designer", "high"))
        self.assertTrue(role.model and role.instructions)

    def test_effort_override_reaches_the_command(self):
        role = role_script.load_role(role_script.DEFAULT_ROLES_DIR, "design-reviewer", "xhigh")
        command = role_script.build_command(role, role_script.Sandbox.WORKSPACE_WRITE, [], None)
        self.assertIn('model_reasoning_effort="xhigh"', command)

    def test_reviewer_roles_are_read_only_and_others_can_write(self):
        for name in ("design-reviewer", "code-reviewer"):
            self.assertIs(role_script.sandbox_for(name), role_script.Sandbox.READ_ONLY)
        for name in ("sdlc-designer", "implementer", "sdlc-tester"):
            self.assertIs(role_script.sandbox_for(name), role_script.Sandbox.WORKSPACE_WRITE)
        role = role_script.load_role(role_script.DEFAULT_ROLES_DIR, "sdlc-designer")
        command = role_script.build_command(role, role_script.Sandbox.READ_ONLY, [], None)
        self.assertIn('sandbox_mode="read-only"', command)

    def test_resume_puts_the_thread_id_after_exec(self):
        role = role_script.load_role(role_script.DEFAULT_ROLES_DIR, "sdlc-designer")
        command = role_script.build_command(role, role_script.Sandbox.WORKSPACE_WRITE, ["/w"], "thread-1")
        self.assertEqual(command[:4], ["codex", "exec", "resume", "thread-1"])
        self.assertIn('sandbox_workspace_write.writable_roots=["/w"]', command)
        fresh = role_script.build_command(role, role_script.Sandbox.WORKSPACE_WRITE, [], None)
        self.assertNotIn("resume", fresh)

    def test_missing_role_exits_with_code_2_and_lists_roles(self):
        with tempfile.TemporaryDirectory() as tmp:
            roles = Path(tmp)
            (roles / "implementer.toml").write_text(
                'name = "implementer"\nmodel = "m"\nmodel_reasoning_effort = "low"\n'
                "developer_instructions = '''x'''\n")
            argv = ["nope", "--cd", tmp, "--out-dir", tmp, "--prompt-file", tmp, "--roles-dir", tmp]
            errors = io.StringIO()
            with redirect_stderr(errors):
                code = role_script.main(argv)
            self.assertEqual(code, 2)
            self.assertIn("no role file", errors.getvalue())
            self.assertIn("roles: implementer", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
