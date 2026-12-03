"""A tiny git-backed brain for exercising check_candidate.py as a subprocess."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

CHECKER = Path(__file__).resolve().parents[2] / "plugins/second-brain/skills/request/check_candidate.py"
GIT_ENV = {
    "PATH": os.defpath, "HOME": "/nonexistent", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
}
LOCAL_DATE = "2026-12-03"

REGISTRATION = {
    "wiki_root": "wiki/", "allowed_roots": ["wiki/"], "new_only_roots": ["raw/notes/"],
    "protected_paths": ["wiki/desk/schedule.md", "telegram-bot/"],
    "log_path": "wiki/log.md", "index_path": "wiki/index.md",
}

SEED = {
    "wiki/index.md": "# Index\n\n- [[alpha]] - first page\n- [[people/bob]] - bob\n- [[derived-page]] - rolled up\n",
    "wiki/log.md": "# Log\n\n## [2026-01-01] note | seed\n- seed\n",
    "wiki/alpha.md": "---\ncreated: 2026-01-01\nupdated: 2026-01-01\n---\n\n# Alpha\n\nAlpha opens at eight.\n",
    "wiki/people/bob.md": "---\ncreated: 2026-01-01\nupdated: 2026-01-01\nsensitive: true\n---\n\n# Bob\n\nBob.\n",
    "wiki/derived-page.md": ("---\ncreated: 2026-01-01\nupdated: 2026-01-01\nderived: true\n"
                             "derived_from: [alpha]\n---\n\n# Derived\n\nFrom [[alpha]].\n"),
    "wiki/desk/schedule.md": "# Schedule\n",
    "wiki/assets/pic.md": "not a page\n",
    "telegram-bot/queue.json": "{}\n",
    "raw/notes/2026-01-01-old.md": "old note\n",
}


@dataclass(frozen=True)
class Verdict:
    code: int
    ok: bool
    violations: list[dict]

    def rules(self) -> set[int]:
        return {v["rule"] for v in self.violations}

    def details(self) -> str:
        return "; ".join(f"r{v['rule']} {v['path']}: {v['detail']}" for v in self.violations)


class BrainRepo:
    def __init__(self, root: Path, seed: dict[str, str] | None = None) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "-b", "main")
        for path, text in (SEED if seed is None else seed).items():
            self.write(path, text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "seed")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True,
                              env=GIT_ENV, check=False)
        assert done.returncode == 0, f"git {args}: {done.stderr}"
        return done.stdout

    def write(self, path: str, text: str) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def read(self, path: str) -> str:
        return (self.root / path).read_text(encoding="utf-8")

    def append(self, path: str, text: str) -> None:
        self.write(path, self.read(path) + text)

    def append_log(self, header: str | None = None, body: str = "- via test\n") -> None:
        header = header or f"## [{LOCAL_DATE}] note | A test entry"
        self.append("wiki/log.md", f"\n{header}\n{body}")

    def check(self, changes: list[tuple[str, str, str]], *, status: str = "candidate",
              operation: str = "save", cited: list[str] | None = None,
              registration: dict | None = None) -> Verdict:
        request = {"skill_input_version": 1, "local_date": LOCAL_DATE, "operation": operation,
                   "prior": {"answer": "x", "cited_paths": cited} if cited else None}
        candidate = {"status": status, "question": None, "options": None, "reason": None,
                     "changes": [{"path": p, "role": r, "action": a} for p, r, a in changes], "summary": "s"}
        side = self.root.parent / f"{self.root.name}-inputs"
        side.mkdir(exist_ok=True)
        files = {}
        for name, data in (("request", request), ("candidate", candidate),
                           ("registration", registration or REGISTRATION)):
            files[name] = side / f"{name}.json"
            files[name].write_text(json.dumps(data), encoding="utf-8")
        done = subprocess.run(
            [sys.executable, "-I", "-B", str(CHECKER), "--worktree", str(self.root), "--base", self.base,
             "--request", str(files["request"]), "--candidate", str(files["candidate"]),
             "--registration", str(files["registration"])],
            capture_output=True, text=True, check=False)
        assert done.returncode in (0, 1), f"checker crashed: {done.stderr}"
        payload = json.loads(done.stdout)
        return Verdict(done.returncode, payload["ok"], payload["violations"])
