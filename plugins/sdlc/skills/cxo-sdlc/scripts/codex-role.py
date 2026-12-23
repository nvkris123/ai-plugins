#!/usr/bin/env python3
"""Run one SDLC role as a non-interactive Codex session, or resume it with feedback.

The role's model, effort and instructions come from <skill>/roles/<role>.toml, which the
sdlc plugin's scripts/sdlc_build.py generates (override the folder with --roles-dir).
Each run writes into --out-dir:
    thread_id      the Codex session id; pass it to --resume to send feedback
    report.md      the agent's final message (also printed)
    events.jsonl   the full event stream, for debugging

    codex-role.py sdlc-designer --cd REPO --out-dir D --prompt-file brief.md [--add-dir DIR]
    codex-role.py sdlc-designer --cd REPO --out-dir D --prompt-file review.md --resume
    codex-role.py design-reviewer --cd REPO --out-dir D --prompt-file brief.md --effort xhigh  # overrides the role
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))  # the plugin's py_compat.py
from py_compat import StrEnum, tomllib  # noqa: E402  (3.11 features, shimmed for 3.8 and newer)

DEFAULT_ROLES_DIR = Path(__file__).resolve().parent.parent / "roles"
READ_ONLY_ROLES = frozenset({"design-reviewer", "code-reviewer"})
EXIT_USAGE = 2


class Sandbox(StrEnum):
    READ_ONLY = "read-only"
    WORKSPACE_WRITE = "workspace-write"


class RoleNotFoundError(Exception):
    pass


@dataclass(frozen=True)
class CodexRole:
    name: str
    model: str
    effort: str
    instructions: str


def load_role(roles_dir: Path, name: str, effort_override: str | None = None) -> CodexRole:
    """Read roles_dir/<name>.toml; RoleNotFoundError (exit code 2 from main) if it is missing."""
    path = roles_dir / f"{name}.toml"
    if not path.is_file():
        available = ", ".join(sorted(p.stem for p in roles_dir.glob("*.toml"))) or "none"
        raise RoleNotFoundError(f"no role file {path}; roles: {available}")
    data = tomllib.loads(path.read_text())
    return CodexRole(
        name=name,
        model=data["model"],
        effort=effort_override or data["model_reasoning_effort"],
        instructions=data["developer_instructions"],
    )


def sandbox_for(role_name: str) -> Sandbox:
    return Sandbox.READ_ONLY if role_name in READ_ONLY_ROLES else Sandbox.WORKSPACE_WRITE


def toml_value(value: object) -> str:
    """JSON strings and string lists are valid TOML values, so -c can take them as-is."""
    return json.dumps(value)


def build_command(
    role: CodexRole, sandbox: Sandbox, writable: list[str], thread_id: str | None
) -> list[str]:
    command = ["codex", "exec"]
    if thread_id:
        command += ["resume", thread_id]
    command += [
        "--skip-git-repo-check",
        "--json",
        "-m", role.model,
        "-c", f"model_reasoning_effort={toml_value(role.effort)}",
        "-c", f"developer_instructions={toml_value(role.instructions)}",
        "-c", 'approval_policy="never"',  # nobody is there to approve
        "-c", f"sandbox_mode={toml_value(str(sandbox))}",
    ]
    if writable:
        command += ["-c", f"sandbox_workspace_write.writable_roots={toml_value(writable)}"]
    return command


def thread_id_from(events: Path) -> str | None:
    for line in events.read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "thread.started":
            return event["thread_id"]
    return None


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("role", help="role file name in --roles-dir, e.g. sdlc-designer")
    parser.add_argument("--cd", required=True, type=Path, help="repo the agent works in")
    parser.add_argument("--out-dir", required=True, type=Path, help="one directory per agent")
    parser.add_argument("--prompt-file", required=True, type=Path)
    parser.add_argument("--add-dir", action="append", default=[], help="extra writable directory")
    parser.add_argument("--resume", action="store_true", help="continue the session in --out-dir")
    parser.add_argument("--effort", help="override the role file's reasoning effort")
    parser.add_argument("--roles-dir", type=Path, default=DEFAULT_ROLES_DIR,
                        help="folder of role .toml files (default: the skill's roles/)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        role = load_role(args.roles_dir, args.role, args.effort)
    except RoleNotFoundError as error:
        print(error, file=sys.stderr)
        return EXIT_USAGE
    sandbox = sandbox_for(args.role)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    thread_file = args.out_dir / "thread_id"
    thread_id = thread_file.read_text().strip() if args.resume else None
    if args.resume and not thread_id:
        sys.exit(f"--resume: no thread_id in {args.out_dir}")

    writable = [str(Path(d).resolve()) for d in args.add_dir]
    report, events = args.out_dir / "report.md", args.out_dir / "events.jsonl"
    report.unlink(missing_ok=True)
    command = build_command(role, sandbox, writable, thread_id) + ["-o", str(report), "-"]
    with args.prompt_file.open() as stdin, events.open("w") as stdout:
        result = subprocess.run(command, cwd=args.cd, stdin=stdin, stdout=stdout)

    if not thread_id:
        thread_id = thread_id_from(events)
        if thread_id:
            thread_file.write_text(thread_id + "\n")
    print(f"role={args.role} model={role.model} effort={role.effort} "
          f"sandbox={sandbox} thread={thread_id} exit={result.returncode}")
    print(report.read_text() if report.exists() else f"(no report; see {events})")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
