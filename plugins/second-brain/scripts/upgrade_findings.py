"""Preview, apply or check the standing findings rule in existing second brains."""
import argparse
import difflib
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

SETUP = Path(__file__).resolve().parents[1] / "second-brain-setup-instructions.md"
START = "<!-- second-brain:findings:start -->"
END = "<!-- second-brain:findings:end -->"
HOSTS = ("CLAUDE.md", "AGENTS.md")

# Only replace known wording. Keep local routing, attribution and approval rules.
REPLACEMENTS = (
    ("If the answer is worth keeping, offer to file it as a new page. Don't pre-write it\n"
     "   into the reply. A comparison I asked for, an analysis, a connection I found —\n"
     "   these should compound in the wiki like ingested sources do, not evaporate into\n"
     "   chat history.", "Save important, reusable findings as part of the query."),
    ("If the answer is worth keeping, offer to file it as a page; do not pre-write it into the chat reply.",
     "Save important, reusable findings as part of the query."),
    ("**If the answer is worth keeping, offer to file it as a page.** Don't pre-write the page into the reply.",
     "**Save important, reusable findings as part of the query.**"),
    ("answer in layers with citations, offer to file the answer back as a page.",
     "answer in layers with citations and save important, reusable findings."),
    ("Offer to file a page rather than pre-writing one into the reply.",
     "Keep the wiki edits separate from the reply."),
    ("layers, citations, tables, offering to file a page)", "layers, citations, tables)"),
)
STALE = re.compile(r"offer(?:ing)? to (?:file|save)|ask before (?:writing|filing|saving)", re.I)


def findings_block():
    text = SETUP.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError("invalid findings markers in setup instructions")
    return text[text.index(START):text.index(END) + len(END)]


def upgrade(text, block):
    for old, new in REPLACEMENTS:
        text = text.replace(old, new)
    match = STALE.search(text)
    if match:
        line = text.count("\n", 0, match.start()) + 1
        raise ValueError(f"review custom permission wording near line {line}")
    if START in text or END in text:
        if text.count(START) != 1 or text.count(END) != 1 or block not in text:
            raise ValueError("review edited or duplicate findings block")
        return text
    if "does not need a separate save request" in text or block.splitlines()[1] in text:
        raise ValueError("review existing custom findings rule before replacing it")
    if not text.strip() or text.startswith("---"):
        raise ValueError("review empty file or frontmatter manually")
    # Keep the rule early even in long project manuals.
    title, sep, rest = text.partition("\n")
    if title.startswith("# ") and sep:
        return title + "\n\n" + block + "\n\n" + rest.lstrip("\n")
    return block + "\n\n" + text


def plan(root, block, both):
    if not (root / "wiki/index.md").is_file():
        raise ValueError("expected a brain root with wiki/index.md")
    for alternate in ("AGENTS.override.md", ".claude/CLAUDE.md"):
        if (root / alternate).exists():
            raise ValueError(f"review {alternate} first")
    paths = [root / name for name in HOSTS]
    files = set()
    missing = []
    for path in paths:
        if not path.exists() and not path.is_symlink():
            missing.append(path)
            continue
        target = path.resolve(strict=True)
        if target not in paths or not target.is_file() or target.stat().st_nlink != 1:
            raise ValueError(f"unsupported link or file: {path.name}")
        files.add(target)
    if not files:
        raise ValueError("no root project instructions")
    changes = []
    for path in sorted(files):
        original = path.read_bytes()
        raw = original.decode("utf-8")
        newline = "\r\n" if "\r\n" in raw else "\n"
        try:
            result = upgrade(raw.replace("\r\n", "\n"), block)
        except ValueError as error:
            raise ValueError(f"{path.name}: {error}") from error
        updated = result.replace("\n", newline).encode("utf-8")
        if len(updated) > 32768:
            print(f"{path}: exceeds Codex's default 32 KiB project guidance budget", file=sys.stderr)
        if updated != original:
            changes.append((path, original, updated))
    if missing:
        if both:
            changes.append((missing[0], None, files.pop().name))
        else:
            print(f"{root}: no {missing[0].name} (use --both for a shared link)", file=sys.stderr)
    return changes


def apply_change(path, old, new):
    if old is None:
        path.symlink_to(new)
        return
    if path.is_symlink() or path.read_bytes() != old:
        raise ValueError(f"{path} changed during upgrade")
    temp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(new)
        os.chmod(temp.name, stat.S_IMODE(path.stat().st_mode))
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="write the proposed changes")
    mode.add_argument("--check", action="store_true", help="exit 1 if changes are pending")
    parser.add_argument("--both", action="store_true", help="link a missing host file to the existing one")
    parser.add_argument("brains", nargs="+", type=Path, help="one or more brain roots")
    args = parser.parse_args()
    block = findings_block()
    changes = []
    failed = False
    for root in dict.fromkeys(path.resolve() for path in args.brains):
        try:
            pending = plan(root, block, args.both)
            print(f"{root}: {'upgrade needed' if pending else 'current'}")
            changes.extend(pending)
        except (ValueError, OSError, RuntimeError) as error:
            print(f"{root}: {error}", file=sys.stderr)
            failed = True
    if failed:
        return 2  # Preflight every brain before writing any of them.
    if args.check:
        return int(bool(changes))
    for path, old, new in changes:
        if args.apply:
            apply_change(path, old, new)
            print(f"updated {path}")
        elif old is None:
            print(f"link {path} -> {new}")
        else:
            print("".join(difflib.unified_diff(old.decode().splitlines(True),
                          new.decode().splitlines(True), str(path), str(path), n=0)), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
