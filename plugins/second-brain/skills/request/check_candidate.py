#!/usr/bin/env python3
"""Deterministic checker for a `second-brain:request` candidate. No model, stdlib only.

    python3 -I -B check_candidate.py --worktree DIR --base SHA --request FILE \
        --candidate FILE --registration FILE

stdout: {"ok": bool, "violations": [{"rule": int, "path": str|null, "detail": str}]}
exit:   0 ok, 1 violations, 2 usage or internal error

The worktree holds the skill's uncommitted edits on top of --base. The checker reads git state
only (status, show, ls-tree) and never changes anything. Rules 1-8 are described in
`SKILL.md` next to this file. All rules run and all violations are reported.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from enum import IntEnum, StrEnum
from pathlib import Path, PurePosixPath

MAX_FILE_BYTES = 1_048_576  # largest changed file the checker accepts
GIT_TIMEOUT_S = 60
EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_ERROR = 2
EXEC_BITS = 0o111

CREATED_PATH = re.compile(r"^[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)*\.md$")
LOG_HEADER = re.compile(r"^## \[(\d{4}-\d{2}-\d{2})\] (ingest|note) \| \S.*$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FM_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):[ \t]*(.*)$")
FM_ITEM = re.compile(r"^[ \t]+-[ \t]+(.*)$")
FENCE = re.compile(r"```.*?```", re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")
WIKILINK = re.compile(r"(?<!!)\[\[([^\]\n]+)\]\]")
EMBED = re.compile(r"!\[\[([^\]\n]+)\]\]")


class Rule(IntEnum):
    DECLARED = 1
    PATHS = 2
    LOG = 3
    INDEX = 4
    PAGES = 5
    DERIVED = 6
    STATUS = 7
    CORRECTION = 8


class Status(StrEnum):
    CANDIDATE = "candidate"
    NEEDS_CLARIFICATION = "needs_clarification"
    REFUSED = "refused"


class Role(StrEnum):
    SUBJECT = "subject"
    RELATED = "related"
    DERIVED = "derived"
    SOURCE = "source"
    INDEX = "index"
    LOG = "log"


class Action(StrEnum):
    CREATED = "created"
    UPDATED = "updated"


class PorcelainCode(StrEnum):
    MODIFIED = " M"
    UNTRACKED = "??"
    IGNORED = "!!"


RAW_NOTES = "raw/notes/"


@dataclass(frozen=True)
class Violation:
    rule: int
    path: str | None
    detail: str

    def to_json(self) -> dict[str, object]:
        return {"rule": self.rule, "path": self.path, "detail": self.detail}


@dataclass(frozen=True)
class Registration:
    wiki_root: str
    allowed_roots: tuple[str, ...]
    new_only_roots: tuple[str, ...]
    protected_paths: tuple[str, ...]
    log_path: str
    index_path: str


@dataclass(frozen=True)
class Change:
    path: str
    role: str
    action: str


@dataclass(frozen=True)
class Candidate:
    status: str
    changes: tuple[Change, ...]


@dataclass(frozen=True)
class RequestFacts:
    local_date: str
    operation: str
    cited_paths: tuple[str, ...]


@dataclass(frozen=True)
class PageIndex:
    by_rel: dict[str, str]  # path relative to wiki_root, no ".md" -> repo path
    by_base: dict[str, list[str]]  # basename (no ".md") -> repo paths, sorted


class UsageError(Exception):
    """The inputs are unusable; reported as exit 2."""


# --------------------------------------------------------------------------- git

def git_env() -> dict[str, str]:
    """No hooks, no global or system config, no prompts (mirrors the coordinator)."""
    return {
        "PATH": os.defpath, "HOME": "/nonexistent", "LANG": "C.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0", "GIT_LITERAL_PATHSPECS": "1",
        "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": "/dev/null",
    }


def run_git(worktree: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", "-C", str(worktree), *args], capture_output=True, env=git_env(),
        timeout=GIT_TIMEOUT_S, check=False,
    )


def git_show(worktree: Path, base: str, path: str) -> bytes | None:
    done = run_git(worktree, "show", f"{base}:{path}")
    return done.stdout if done.returncode == 0 else None


def list_base_paths(worktree: Path, base: str) -> list[str]:
    done = run_git(worktree, "ls-tree", "-r", "-z", "--name-only", base)
    if done.returncode != 0:
        raise UsageError(f"git ls-tree failed: {done.stderr.decode('utf-8', 'replace').strip()}")
    return [p.decode("utf-8", "replace") for p in done.stdout.split(b"\0") if p]


def read_porcelain(worktree: Path) -> list[tuple[str, str]]:
    done = run_git(worktree, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored=matching")
    if done.returncode != 0:
        raise UsageError(f"git status failed: {done.stderr.decode('utf-8', 'replace').strip()}")
    fields = done.stdout.split(b"\0")
    entries: list[tuple[str, str]] = []
    index = 0
    while index < len(fields):
        raw = fields[index]
        index += 1
        if not raw:
            continue
        code, path = raw[:2].decode("ascii", "replace"), raw[3:].decode("utf-8", "replace")
        entries.append((code, path))
        if code[0] in "RC" or code[1] in "RC":
            index += 1  # a rename or copy carries its source path as the next field
    return entries


# --------------------------------------------------------------------------- frontmatter and links

class FrontmatterError(ValueError):
    pass


def _clean_scalar(value: str) -> str:
    value = re.sub(r"\s+#.*$", "", value).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    return value


def _parse_inline_list(value: str) -> list[str]:
    inner = value[1:-1]
    return [_clean_scalar(part) for part in inner.split(",") if part.strip()]


def parse_frontmatter(text: str) -> dict[str, str | list[str]] | None:
    """Strict line parser: `key: scalar`, `key: [a, b]`, `key:` plus `  - item` lines."""
    if not text.startswith("---\n"):
        return None
    lines = text.split("\n")
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise FrontmatterError("frontmatter is not closed") from exc
    result: dict[str, str | list[str]] = {}
    last_key: str | None = None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = FM_ITEM.match(line)
        if item:
            last_key = _append_item(result, last_key, _clean_scalar(item.group(1)))
            continue
        match = FM_KEY.match(line)
        if not match:
            raise FrontmatterError(f"cannot parse frontmatter line: {line!r}")
        key, value = match.group(1), match.group(2).strip()
        if value.startswith("["):
            if not value.endswith("]"):
                raise FrontmatterError(f"unterminated list for {key}")
            result[key] = _parse_inline_list(value)
        else:
            result[key] = _clean_scalar(value)
        last_key = key
    return result


def _append_item(result: dict[str, str | list[str]], key: str | None, item: str) -> str:
    if key is None:
        raise FrontmatterError("list item without a key")
    current = result[key]
    if isinstance(current, str) and current:
        raise FrontmatterError(f"list item under scalar key {key}")
    result[key] = [*(current if isinstance(current, list) else []), item]
    return key


def frontmatter_of(data: bytes | None) -> dict[str, str | list[str]] | None:
    if data is None:
        return None
    return parse_frontmatter(data.decode("utf-8", "replace"))


def is_true(fm: dict[str, str | list[str]] | None, key: str) -> bool:
    return fm is not None and fm.get(key) == "true"


def _strip_code(text: str) -> str:
    return INLINE_CODE.sub("", FENCE.sub("", text))


def link_target(raw: str) -> str:
    return raw.split("|", 1)[0].split("#", 1)[0].strip()


def wikilinks(text: str) -> set[str]:
    return {t for t in (link_target(m) for m in WIKILINK.findall(_strip_code(text))) if t}


def embeds(text: str) -> set[str]:
    return {t for t in (link_target(m) for m in EMBED.findall(_strip_code(text))) if t}


# --------------------------------------------------------------------------- link resolution

def build_page_index(paths: list[str], wiki_root: str) -> PageIndex:
    root = wiki_root.rstrip("/") + "/"
    by_rel: dict[str, str] = {}
    by_base: dict[str, list[str]] = {}
    for path in sorted(paths):
        if not path.startswith(root) or not path.endswith(".md"):
            continue
        rel = path[len(root):-3]
        if "assets" in PurePosixPath(rel).parts[:-1]:
            continue
        by_rel[rel] = path
        by_base.setdefault(PurePosixPath(rel).name, []).append(path)
    return PageIndex(by_rel, by_base)


def resolve_link(target: str, linking_file: str, pages_by_rel: dict[str, str],
                 pages_by_base: dict[str, list[str]], wiki_root: str) -> str | None:
    """Exact path, then walk up from the linking file's directory, then bare basename.

    A parameterised copy of the order in `skills/move/move-page.py` `resolve()`; kept here so
    this checker stays a standalone script.
    """
    t = target.strip()
    if t.endswith(".md"):
        t = t[:-3]
    if t in pages_by_rel:
        return pages_by_rel[t]
    root = PurePosixPath(wiki_root.rstrip("/"))
    directory = PurePosixPath(linking_file).parent
    while True:
        try:
            rel = str((directory / t).relative_to(root))
        except ValueError:
            break
        if rel in pages_by_rel:
            return pages_by_rel[rel]
        if directory == root:
            break
        directory = directory.parent
    if "/" not in t:
        hits = pages_by_base.get(t, [])
        if hits:
            return hits[0]
    return None


# --------------------------------------------------------------------------- checker state

class Checker:
    def __init__(self, worktree: Path, base: str, request: RequestFacts, candidate: Candidate,
                 reg: Registration) -> None:
        self.wt, self.base, self.request, self.candidate, self.reg = worktree, base, request, candidate, reg
        self.violations: list[Violation] = []
        self.actual: dict[str, str] = {}
        self._new_cache: dict[str, bytes | None] = {}
        self._base_cache: dict[str, bytes | None] = {}
        self.wiki_prefix = reg.wiki_root.rstrip("/") + "/"
        self.base_index = build_page_index(list_base_paths(worktree, base), reg.wiki_root)
        self.new_index = build_page_index(self._worktree_paths(), reg.wiki_root)

    def add(self, rule: Rule, path: str | None, detail: str) -> None:
        self.violations.append(Violation(int(rule), path, detail))

    def new_bytes(self, path: str) -> bytes | None:
        if path not in self._new_cache:
            target = self.wt / path
            try:
                self._new_cache[path] = target.read_bytes() if target.is_file() else None
            except OSError:
                self._new_cache[path] = None
        return self._new_cache[path]

    def base_bytes(self, path: str) -> bytes | None:
        if path not in self._base_cache:
            self._base_cache[path] = git_show(self.wt, self.base, path)
        return self._base_cache[path]

    def _worktree_paths(self) -> list[str]:
        root = self.wt / self.wiki_prefix.rstrip("/")
        if not root.is_dir():
            return []
        return [p.relative_to(self.wt).as_posix() for p in root.rglob("*.md") if p.is_file() and not p.is_symlink()]

    def fm_new(self, path: str) -> dict[str, str | list[str]] | None:
        try:
            return frontmatter_of(self.new_bytes(path))
        except FrontmatterError:
            return None

    def under_wiki(self, path: str) -> bool:
        return path.startswith(self.wiki_prefix) and path.endswith(".md")

    def run(self) -> list[Violation]:
        entries = read_porcelain(self.wt)
        self.check_status_and_paths(entries)
        self.check_rule7(entries)
        if self.candidate.status != Status.CANDIDATE:
            return self.violations
        self.check_declared()
        self.check_log()
        self.check_index()
        self.check_pages()
        self.check_derived()
        self.check_correction()
        return self.violations

    # ----- rule 2 (and the actual-set construction used by rule 1)

    def check_status_and_paths(self, entries: list[tuple[str, str]]) -> None:
        for code, path in entries:
            if code == PorcelainCode.MODIFIED:
                self.actual[path] = Action.UPDATED
            elif code == PorcelainCode.UNTRACKED:
                self.actual[path] = Action.CREATED
            else:
                kind = "ignored file" if code == PorcelainCode.IGNORED else f"status {code!r}"
                self.add(Rule.PATHS, path, f"{kind}: only updated and created files are allowed")
                continue
            self.check_path(path, self.actual[path])

    def check_path(self, path: str, action: str) -> None:
        reg = self.reg
        in_allowed = any(path.startswith(root) for root in reg.allowed_roots)
        in_new_only = action == Action.CREATED and any(path.startswith(root) for root in reg.new_only_roots)
        if not (in_allowed or in_new_only):
            self.add(Rule.PATHS, path, "path is outside the allowed roots")
        for protected in reg.protected_paths:
            if path == protected or (protected.endswith("/") and path.startswith(protected)):
                self.add(Rule.PATHS, path, "path is protected")
        if action == Action.CREATED and not CREATED_PATH.match(path):
            self.add(Rule.PATHS, path, "created file name must be kebab-case ASCII ending in .md")
        self.check_file_shape(path)

    def check_file_shape(self, path: str) -> None:
        target = self.wt / path
        try:
            info = target.lstat()
        except OSError:
            self.add(Rule.PATHS, path, "file cannot be read")
            return
        if target.is_symlink() or not target.is_file():
            self.add(Rule.PATHS, path, "not a regular file")
            return
        if info.st_mode & EXEC_BITS:
            self.add(Rule.PATHS, path, "file is executable")
        if info.st_size > MAX_FILE_BYTES:
            self.add(Rule.PATHS, path, f"file is larger than {MAX_FILE_BYTES} bytes")
            return
        try:
            target.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            self.add(Rule.PATHS, path, "file is not valid UTF-8")

    # ----- rule 7

    def check_rule7(self, entries: list[tuple[str, str]]) -> None:
        status = self.candidate.status
        if status in (Status.NEEDS_CLARIFICATION, Status.REFUSED):
            if entries or self.candidate.changes:
                self.add(Rule.STATUS, None, f"{status} must leave no edits and declare no changes")
        elif status == Status.CANDIDATE:
            if not self.candidate.changes:
                self.add(Rule.STATUS, None, "a candidate must declare at least one change")
            if not any(code in (PorcelainCode.MODIFIED, PorcelainCode.UNTRACKED) for code, _ in entries):
                self.add(Rule.STATUS, None, "a candidate must leave edits in the worktree")

    # ----- rule 1

    def check_declared(self) -> None:
        declared: dict[str, Change] = {}
        for change in self.candidate.changes:
            if change.path in declared:
                self.add(Rule.DECLARED, change.path, "path declared more than once")
            declared[change.path] = change
        for path, change in declared.items():
            if path not in self.actual:
                self.add(Rule.DECLARED, path, "declared but not changed in the worktree")
            elif self.actual[path] != change.action:
                self.add(Rule.DECLARED, path, f"declared {change.action} but actually {self.actual[path]}")
            self.check_role(change)
        for path in self.actual:
            if path not in declared:
                self.add(Rule.DECLARED, path, "changed in the worktree but not declared")

    def check_role(self, change: Change) -> None:
        reg, path, role = self.reg, change.path, change.role
        if role not in {r.value for r in Role}:
            self.add(Rule.DECLARED, path, f"unknown role {role!r}")
            return
        facts = {
            Role.LOG: path == reg.log_path,
            Role.INDEX: path == reg.index_path,
            Role.SOURCE: path.startswith(self.wiki_prefix + "sources/") or path.startswith(RAW_NOTES),
            Role.DERIVED: is_true(self.fm_new(path), "derived"),
        }
        fitting = {r for r, holds in facts.items() if holds}
        if fitting and role not in {r.value for r in fitting}:
            self.add(Rule.DECLARED, path, "role must be " + " or ".join(sorted(r.value for r in fitting)))
        for special, holds in facts.items():
            if role == special and not holds:
                self.add(Rule.DECLARED, path, f"role {special.value} does not fit this path")

    # ----- rule 3

    def check_log(self) -> None:
        log = self.reg.log_path
        if self.actual.get(log) != Action.UPDATED:
            self.add(Rule.LOG, log, "the log must be updated")
            return
        base, new = self.base_bytes(log) or b"", self.new_bytes(log)
        if new is None or not new.startswith(base):
            self.add(Rule.LOG, log, "the log may only be appended to")
            return
        suffix = new[len(base):]
        if base and not base.endswith(b"\n"):
            self.add(Rule.LOG, log, "the appended entry must start on a new line")
        headers = [ln for ln in suffix.decode("utf-8", "replace").splitlines() if ln.startswith("## [")]
        if len(headers) != 1:
            self.add(Rule.LOG, log, f"exactly one log entry must be appended, found {len(headers)}")
            return
        match = LOG_HEADER.match(headers[0])
        if not match:
            self.add(Rule.LOG, log, "log entry header is malformed")
        elif match.group(1) != self.request.local_date:
            self.add(Rule.LOG, log, f"log entry date must be {self.request.local_date}")

    # ----- rule 4

    def index_targets(self, index: PageIndex, data: bytes | None) -> set[str]:
        if data is None:
            return set()
        resolved = (resolve_link(t, self.reg.index_path, index.by_rel, index.by_base, self.reg.wiki_root)
                    for t in wikilinks(data.decode("utf-8", "replace")))
        return {path for path in resolved if path}

    def check_index(self) -> None:
        reg = self.reg
        created = [p for p, a in self.actual.items()
                   if a == Action.CREATED and self.under_wiki(p) and p not in (reg.index_path, reg.log_path)]
        if not created and reg.index_path not in self.actual:
            return
        new_targets = self.index_targets(self.new_index, self.new_bytes(reg.index_path))
        for path in created:
            if path not in new_targets:
                self.add(Rule.INDEX, path, "new page has no resolving link in the index")
        for path in sorted(self.index_targets(self.base_index, self.base_bytes(reg.index_path)) - new_targets):
            self.add(Rule.INDEX, path, "an index entry disappeared")

    # ----- rule 5

    def check_pages(self) -> None:
        for path, action in sorted(self.actual.items()):
            if self.under_wiki(path):
                self.check_page(path, action)
        self.check_duplicate_basenames()

    def check_page(self, path: str, action: str) -> None:
        reg = self.reg
        new_bytes = self.new_bytes(path)
        if new_bytes is None:
            return
        text = new_bytes.decode("utf-8", "replace")
        try:
            fm = parse_frontmatter(text)
        except FrontmatterError as exc:
            self.add(Rule.PAGES, path, str(exc))
            fm = None
        if action == Action.CREATED and path not in (reg.index_path, reg.log_path):
            for key in ("created", "updated"):
                value = fm.get(key) if fm else None
                if not isinstance(value, str) or not DATE.match(value):
                    self.add(Rule.PAGES, path, f"frontmatter needs {key}: YYYY-MM-DD")
        base_data = self.base_bytes(path)
        self.check_sensitive(path, base_data, fm)
        self.check_new_links(path, text, base_data)

    def check_sensitive(self, path: str, base_data: bytes | None, fm: dict[str, str | list[str]] | None) -> None:
        try:
            base_fm = frontmatter_of(base_data)
        except FrontmatterError:
            return
        if is_true(base_fm, "sensitive") and not is_true(fm, "sensitive"):
            self.add(Rule.PAGES, path, "sensitive: true must not be removed")

    def check_new_links(self, path: str, text: str, base_data: bytes | None) -> None:
        base_text = base_data.decode("utf-8", "replace") if base_data else ""
        for target in sorted(wikilinks(text) - wikilinks(base_text)):
            if resolve_link(target, path, self.new_index.by_rel, self.new_index.by_base,
                            self.reg.wiki_root) is None:
                self.add(Rule.PAGES, path, f"new link [[{target}]] does not resolve")
        for target in sorted(embeds(text) - embeds(base_text)):
            self.add(Rule.PAGES, path, f"new transclusion ![[{target}]] is not allowed")

    def check_duplicate_basenames(self) -> None:
        def dups(index: PageIndex) -> set[str]:
            return {name for name, paths in index.by_base.items() if len(paths) > 1}
        for name in sorted(dups(self.new_index) - dups(self.base_index)):
            self.add(Rule.PAGES, None, f"basename {name}.md is now duplicated under the wiki")

    # ----- rule 6

    def check_derived(self) -> None:
        reg = self.reg
        changed = {p for p in self.actual if p not in (reg.log_path, reg.index_path)}
        declared_roles = {c.path: c.role for c in self.candidate.changes}
        for page in sorted(self.new_index.by_rel.values()):
            fm = self.fm_new(page)
            if not is_true(fm, "derived"):
                continue
            sources = fm.get("derived_from", []) if fm else []
            resolved = {resolve_link(s, page, self.new_index.by_rel, self.new_index.by_base, reg.wiki_root)
                        for s in (sources if isinstance(sources, list) else [sources])}
            touched = sorted((resolved - {None, page}) & changed)
            if touched and declared_roles.get(page) != Role.DERIVED:
                self.add(Rule.DERIVED, page, f"derived page must be updated with role derived (sources changed: {touched[0]})")

    # ----- rule 8

    def check_correction(self) -> None:
        if self.request.operation != "correct" or not self.request.cited_paths:
            return
        subjects = {c.path for c in self.candidate.changes if c.role == Role.SUBJECT}
        if not subjects & set(self.request.cited_paths):
            self.add(Rule.CORRECTION, None, "a correction must change a cited page with role subject")


# --------------------------------------------------------------------------- inputs and entry point

def load_json(path: str) -> dict[str, object]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise UsageError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise UsageError(f"{path} must hold a JSON object")
    return data


def as_str_tuple(value: object, label: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise UsageError(f"{label} must be a list of strings")
    return tuple(value)


def parse_registration(data: dict[str, object]) -> Registration:
    try:
        return Registration(
            wiki_root=str(data["wiki_root"]), allowed_roots=as_str_tuple(data["allowed_roots"], "allowed_roots"),
            new_only_roots=as_str_tuple(data["new_only_roots"], "new_only_roots"),
            protected_paths=as_str_tuple(data["protected_paths"], "protected_paths"),
            log_path=str(data["log_path"]), index_path=str(data["index_path"]),
        )
    except KeyError as exc:
        raise UsageError(f"registration is missing {exc}") from exc


def parse_candidate(data: dict[str, object]) -> Candidate:
    changes = data.get("changes") or []
    if not isinstance(changes, list):
        raise UsageError("candidate changes must be a list")
    try:
        parsed = tuple(Change(str(c["path"]), str(c["role"]), str(c["action"])) for c in changes)
        return Candidate(status=str(data["status"]), changes=parsed)
    except (KeyError, TypeError) as exc:
        raise UsageError(f"candidate is malformed: {exc}") from exc


def parse_request(data: dict[str, object]) -> RequestFacts:
    prior = data.get("prior")
    cited = prior.get("cited_paths", []) if isinstance(prior, dict) else []
    try:
        return RequestFacts(str(data["local_date"]), str(data["operation"]), as_str_tuple(cited, "cited_paths"))
    except KeyError as exc:
        raise UsageError(f"request is missing {exc}") from exc


def parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Check a second-brain:request candidate.")
    for name in ("worktree", "base", "request", "candidate", "registration"):
        ap.add_argument(f"--{name}", required=True)
    return ap.parse_args(argv)


def main(argv: list[str]) -> int:
    try:
        args = parse_args(argv)
        request = parse_request(load_json(args.request))
        candidate = parse_candidate(load_json(args.candidate))
        reg = parse_registration(load_json(args.registration))
        violations = Checker(Path(args.worktree), args.base, request, candidate, reg).run()
    except UsageError as exc:
        print(f"check_candidate: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"check_candidate: internal error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(json.dumps({"ok": not violations, "violations": [v.to_json() for v in violations]}))
    return EXIT_VIOLATIONS if violations else EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
