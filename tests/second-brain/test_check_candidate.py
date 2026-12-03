"""One passing and at least one failing case per rule of check_candidate.py (rules 1-8)."""

from __future__ import annotations

import importlib.util
import os
import stat
import sys
from pathlib import Path

import pytest

from brain_repo import CHECKER, BrainRepo

LOG = ("wiki/log.md", "log", "updated")
INDEX = ("wiki/index.md", "index", "updated")


def load_checker():
    spec = importlib.util.spec_from_file_location("check_candidate_under_test", CHECKER)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def brain(tmp_path: Path) -> BrainRepo:
    return BrainRepo(tmp_path / "brain")


def add_page(brain: BrainRepo, slug: str = "carol", body: str = "Carol.\n") -> None:
    brain.write(f"wiki/{slug}.md", f"---\ncreated: 2026-12-03\nupdated: 2026-12-03\n---\n\n# {slug}\n\n{body}")
    brain.append("wiki/index.md", f"- [[{slug}]] - new page\n")
    brain.append_log()


def good_save(brain: BrainRepo):
    add_page(brain)
    return brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])


# ----- rule 1: declared equals actual

def test_rule1_pass_new_page_index_log(brain):
    verdict = good_save(brain)
    assert verdict.ok, verdict.details()
    assert verdict.code == 0


def test_rule1_undeclared_change_fails(brain):
    add_page(brain)
    brain.append("wiki/alpha.md", "\nExtra.\n")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert 1 in verdict.rules() and not verdict.ok


def test_rule1_declared_but_unchanged_and_wrong_action_fail(brain):
    add_page(brain)
    verdict = brain.check([("wiki/carol.md", "subject", "updated"), INDEX, LOG, ("wiki/alpha.md", "related", "updated")])
    assert 1 in verdict.rules()
    assert "declared updated but actually created" in verdict.details()
    assert "declared but not changed" in verdict.details()


def test_rule1_duplicate_declaration_fails(brain):
    add_page(brain)
    verdict = brain.check([("wiki/carol.md", "subject", "created"), ("wiki/carol.md", "related", "created"), INDEX, LOG])
    assert "declared more than once" in verdict.details()


@pytest.mark.parametrize(("path", "role"), [
    ("wiki/carol.md", "log"), ("wiki/carol.md", "index"), ("wiki/carol.md", "source"),
    ("wiki/carol.md", "derived"), ("wiki/log.md", "subject"), ("wiki/index.md", "related"),
])
def test_rule1_role_must_fit_path(brain, path, role):
    add_page(brain)
    changes = [(p, r, a) for p, r, a in [("wiki/carol.md", "subject", "created"), INDEX, LOG] if p != path]
    changes.append((path, role, "created" if path == "wiki/carol.md" else "updated"))
    verdict = brain.check(changes)
    assert 1 in verdict.rules(), verdict.details()


def test_rule1_source_and_derived_roles_pass(brain):
    brain.write("wiki/sources/talk.md", "---\ncreated: 2026-12-03\nupdated: 2026-12-03\n---\n\n# Talk\n")
    brain.append("wiki/index.md", "- [[sources/talk]] - a talk\n")
    brain.append("wiki/alpha.md", "\nSee [[sources/talk]].\n")
    brain.append("wiki/derived-page.md", "\nRefreshed.\n")
    brain.append_log("## [2026-12-03] ingest | Talk")
    verdict = brain.check([
        ("wiki/sources/talk.md", "source", "created"), INDEX, LOG,
        ("wiki/alpha.md", "subject", "updated"), ("wiki/derived-page.md", "derived", "updated")])
    assert verdict.ok, verdict.details()


# ----- rule 2: paths

def test_rule2_deletion_fails(brain):
    add_page(brain)
    (brain.root / "wiki/people/bob.md").unlink()
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert 2 in verdict.rules() and "status ' D'" in verdict.details()


def test_rule2_rename_and_staged_entries_fail(brain):
    add_page(brain)
    brain.git("mv", "wiki/alpha.md", "wiki/alpha-renamed.md")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert 2 in verdict.rules()
    brain.git("reset", "-q")
    brain.git("add", "wiki/carol.md")
    assert 2 in brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG]).rules()


def test_rule2_ignored_file_fails(brain):
    brain.write(".gitignore", "*.tmp\n")
    brain.git("add", ".gitignore")
    brain.git("commit", "-q", "-m", "ignore")
    brain.base = brain.git("rev-parse", "HEAD").strip()
    add_page(brain)
    brain.write("wiki/scratch.tmp", "x")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert "ignored file" in verdict.details()


def test_rule2_protected_and_outside_roots_fail(brain):
    add_page(brain)
    brain.append("wiki/desk/schedule.md", "- x\n")
    brain.write("telegram-bot/new.json", "{}\n")
    brain.write("notes/loose.md", "x\n")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG,
                           ("wiki/desk/schedule.md", "related", "updated"),
                           ("telegram-bot/new.json", "related", "created"), ("notes/loose.md", "related", "created")])
    text = verdict.details()
    assert text.count("path is protected") == 2 and "outside the allowed roots" in text


def test_rule2_new_only_root_accepts_create_but_not_update(brain):
    add_page(brain)
    brain.write("raw/notes/2026-12-03-fact.md", "A fact.\n")
    ok = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG, ("raw/notes/2026-12-03-fact.md", "source", "created")])
    assert ok.ok, ok.details()
    brain.append("raw/notes/2026-01-01-old.md", "edit\n")
    bad = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG, ("raw/notes/2026-12-03-fact.md", "source", "created"),
                       ("raw/notes/2026-01-01-old.md", "source", "updated")])
    assert 2 in bad.rules()


@pytest.mark.parametrize("name", ["Carol.md", "carol_x.md", "carol.txt", "-carol.md", "sub dir/carol.md"])
def test_rule2_created_name_pattern_fails(brain, name):
    brain.write(f"wiki/{name}", "---\ncreated: 2026-12-03\nupdated: 2026-12-03\n---\nx\n")
    brain.append_log()
    verdict = brain.check([(f"wiki/{name}", "subject", "created"), LOG])
    assert 2 in verdict.rules(), verdict.details()


def test_rule2_symlink_executable_oversize_and_bad_utf8_fail(brain):
    add_page(brain)
    (brain.root / "wiki/link.md").symlink_to("alpha.md")
    brain.write("wiki/exec.md", "---\ncreated: 2026-12-03\nupdated: 2026-12-03\n---\n")
    os.chmod(brain.root / "wiki/exec.md", os.stat(brain.root / "wiki/exec.md").st_mode | stat.S_IXUSR)
    (brain.root / "wiki/big.md").write_bytes(b"x" * (1_048_576 + 1))
    (brain.root / "wiki/bad.md").write_bytes(b"\xff\xfe")
    paths = ["link", "exec", "big", "bad"]
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG] + [(f"wiki/{p}.md", "related", "created") for p in paths])
    text = verdict.details()
    for needle in ("not a regular file", "executable", "larger than", "not valid UTF-8"):
        assert needle in text, text


# ----- rule 3: log

def test_rule3_missing_log_fails(brain):
    add_page(brain)
    brain.write("wiki/log.md", brain.git("show", "HEAD:wiki/log.md"))
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX])
    assert 3 in verdict.rules() and "log must be updated" in verdict.details()


def test_rule3_log_rewritten_not_appended_fails(brain):
    add_page(brain)
    brain.write("wiki/log.md", "# Log\n\n## [2026-12-03] note | Replaced\n- x\n")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert "only be appended" in verdict.details()


@pytest.mark.parametrize(("suffix", "needle"), [
    ("\n## [2026-12-03] note | One\n- a\n\n## [2026-12-03] note | Two\n- b\n", "exactly one log entry"),
    ("\n## [2026-12-02] note | Wrong date\n- a\n", "date must be 2026-12-03"),
    ("\n## [2026-12-03] query | Bad op\n- a\n", "malformed"),
    ("\nno header here\n", "found 0"),
])
def test_rule3_entry_shape_fails(brain, suffix, needle):
    add_page(brain)
    brain.write("wiki/log.md", brain.git("show", "HEAD:wiki/log.md") + suffix)
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert needle in verdict.details(), verdict.details()


def test_rule3_append_must_start_on_a_new_line(brain):
    brain.write("wiki/log.md", "# Log\n\n## [2026-01-01] note | seed\n- seed")
    brain.git("commit", "-aq", "-m", "no trailing newline")
    brain.base = brain.git("rev-parse", "HEAD").strip()
    add_page(brain)
    brain.write("wiki/log.md", brain.git("show", "HEAD:wiki/log.md") + "## [2026-12-03] note | glued\n- a\n")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert "new line" in verdict.details()


# ----- rule 4: index

def test_rule4_new_page_without_index_link_fails(brain):
    brain.write("wiki/carol.md", "---\ncreated: 2026-12-03\nupdated: 2026-12-03\n---\n# Carol\n")
    brain.append_log()
    verdict = brain.check([("wiki/carol.md", "subject", "created"), LOG])
    assert 4 in verdict.rules() and "no resolving link" in verdict.details()


def test_rule4_removed_index_entry_fails_but_edited_summary_passes(brain):
    add_page(brain)
    index = brain.read("wiki/index.md")
    edited = index.replace("- [[alpha]] - first page", "- [[alpha]] - first page, reworded")
    brain.write("wiki/index.md", edited)
    assert brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG]).ok
    brain.write("wiki/index.md", edited.replace("- [[people/bob]] - bob\n", ""))
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert 4 in verdict.rules() and "disappeared" in verdict.details()


def test_rule4_link_must_resolve_to_the_new_page(brain):
    add_page(brain)
    brain.write("wiki/index.md", brain.read("wiki/index.md").replace("[[carol]]", "[[nobody]]"))
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert 4 in verdict.rules()


# ----- rule 5: pages

def test_rule5_frontmatter_parse_failure(brain):
    add_page(brain)
    brain.write("wiki/carol.md", "---\ncreated: 2026-12-03\nthis is not a key\n---\n# Carol\n")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert 5 in verdict.rules() and "cannot parse frontmatter" in verdict.details()


def test_rule5_created_page_needs_dates(brain):
    add_page(brain)
    brain.write("wiki/carol.md", "---\ncreated: yesterday\n---\n# Carol\n")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG])
    assert "needs created" in verdict.details() and "needs updated" in verdict.details()


def test_rule5_list_forms_parse(brain):
    add_page(brain)
    brain.write("wiki/carol.md", ("---\ncreated: 2026-12-03\nupdated: 2026-12-03\nsources: [a, b]\n"
                                  "aliases:\n  - Carol C\n  - C\nkind: org   # a comment\n---\n# Carol\n"))
    assert brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG]).ok


def test_rule5_sensitive_removal_fails(brain):
    add_page(brain)
    brain.write("wiki/people/bob.md", "---\ncreated: 2026-01-01\nupdated: 2026-12-03\n---\n# Bob\n")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG, ("wiki/people/bob.md", "related", "updated")])
    assert "sensitive: true must not be removed" in verdict.details()


def test_rule5_new_link_must_resolve_and_embeds_are_refused(brain):
    add_page(brain)
    bob = ("wiki/people/bob.md", "related", "updated")
    brain.append("wiki/people/bob.md", "\nSee [[missing-page]] and ![[alpha]].\n")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG, bob])
    text = verdict.details()
    assert "[[missing-page]] does not resolve" in text and "transclusion" in text
    brain.write("wiki/people/bob.md", brain.git("show", "HEAD:wiki/people/bob.md") + "\nSee [[people/bob|Bob]] and [[carol#Top]].\n")
    assert brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG, bob]).ok


def test_rule5_existing_dangling_link_is_not_new(brain):
    brain.append("wiki/people/bob.md", "\nOld [[ghost]].\n")
    brain.git("commit", "-aq", "-m", "dangling")
    brain.base = brain.git("rev-parse", "HEAD").strip()
    add_page(brain)
    brain.append("wiki/people/bob.md", "\nMore text.\n")
    assert brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG, ("wiki/people/bob.md", "related", "updated")]).ok


def test_rule5_duplicate_basename_fails_unless_already_duplicated(brain):
    add_page(brain)
    brain.write("wiki/people/alpha.md", "---\ncreated: 2026-12-03\nupdated: 2026-12-03\n---\n# Dup\n")
    brain.append("wiki/index.md", "- [[people/alpha]] - dup\n")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG, ("wiki/people/alpha.md", "related", "created")])
    assert "duplicated" in verdict.details()


def test_rule5_assets_basenames_do_not_count(brain):
    add_page(brain)
    brain.write("wiki/assets/alpha.md", "x\n")
    verdict = brain.check([("wiki/carol.md", "subject", "created"), INDEX, LOG, ("wiki/assets/alpha.md", "related", "created")])
    assert "duplicated" not in verdict.details()


# ----- link resolution (the move-page.py order)

def test_resolve_link_order_exact_walkup_basename_and_slash_rule():
    mod = load_checker()
    paths = ["wiki/alpha.md", "wiki/people/bob.md", "wiki/desk/plan.md", "wiki/desk/people/zed.md",
             "wiki/other/bob.md", "wiki/deep/er/leaf.md"]
    index = mod.build_page_index(paths, "wiki/")

    def resolve(target, linker):
        return mod.resolve_link(target, linker, index.by_rel, index.by_base, "wiki/")

    assert resolve("people/bob", "wiki/desk/plan.md") == "wiki/people/bob.md"  # exact
    assert resolve("people/zed", "wiki/desk/plan.md") == "wiki/desk/people/zed.md"  # exact misses, walk-up from the linker
    assert resolve("people/zed", "wiki/alpha.md") is None  # a slash target never falls back to basename
    assert resolve("leaf", "wiki/alpha.md") == "wiki/deep/er/leaf.md"  # bare basename
    assert resolve("bob", "wiki/alpha.md") == "wiki/other/bob.md"  # first sorted hit
    assert resolve("alpha.md", "wiki/desk/plan.md") == "wiki/alpha.md"
    assert resolve("nowhere", "wiki/alpha.md") is None


# ----- rule 6: derived pages

def test_rule6_derived_page_missed_fails_and_updated_passes(brain):
    brain.append("wiki/alpha.md", "\nNew fact.\n")
    brain.append_log()
    missed = brain.check([("wiki/alpha.md", "subject", "updated"), LOG])
    assert 6 in missed.rules() and "derived-page" in missed.details()
    brain.append("wiki/derived-page.md", "\nRefreshed.\n")
    fixed = brain.check([("wiki/alpha.md", "subject", "updated"), LOG, ("wiki/derived-page.md", "derived", "updated")])
    assert fixed.ok, fixed.details()


def test_rule6_derived_declared_with_wrong_role_fails(brain):
    brain.append("wiki/alpha.md", "\nNew fact.\n")
    brain.append("wiki/derived-page.md", "\nRefreshed.\n")
    brain.append_log()
    verdict = brain.check([("wiki/alpha.md", "subject", "updated"), LOG, ("wiki/derived-page.md", "related", "updated")])
    assert 6 in verdict.rules() or 1 in verdict.rules()


# ----- rule 7: status and diff agree

@pytest.mark.parametrize("status", ["needs_clarification", "refused"])
def test_rule7_clean_worktree_passes_for_non_candidates(brain, status):
    assert brain.check([], status=status).ok


@pytest.mark.parametrize("status", ["needs_clarification", "refused"])
def test_rule7_edits_or_changes_with_non_candidate_fail(brain, status):
    brain.append("wiki/alpha.md", "\nsneaky\n")
    assert 7 in brain.check([], status=status).rules()
    brain.git("checkout", "-q", "--", ".")
    assert 7 in brain.check([("wiki/alpha.md", "subject", "updated")], status=status).rules()


def test_rule7_candidate_without_changes_fails(brain):
    verdict = brain.check([])
    assert 7 in verdict.rules() and verdict.code == 1


# ----- rule 8: a correction changes what it cites

def test_rule8_correction_must_change_a_cited_page_as_subject(brain):
    brain.append("wiki/people/bob.md", "\nCorrected.\n")
    brain.append_log()
    changes = [("wiki/people/bob.md", "subject", "updated"), LOG]
    assert 8 in brain.check(changes, operation="correct", cited=["wiki/alpha.md"]).rules()
    assert brain.check(changes, operation="correct", cited=["wiki/people/bob.md"]).ok
    related = [("wiki/people/bob.md", "related", "updated"), LOG]
    assert 8 in brain.check(related, operation="correct", cited=["wiki/people/bob.md"]).rules()
    assert brain.check(changes, operation="correct").ok  # nothing cited, nothing to enforce


# ----- the checker's own contract

def test_usage_error_exits_2(tmp_path):
    import subprocess
    done = subprocess.run([sys.executable, "-I", "-B", str(CHECKER), "--worktree", str(tmp_path)],
                          capture_output=True, text=True, check=False)
    assert done.returncode == 2


def test_all_violations_are_reported_not_just_the_first(brain):
    brain.write("wiki/Bad_Name.md", "no frontmatter\n")
    brain.append("wiki/desk/schedule.md", "x\n")
    verdict = brain.check([("wiki/Bad_Name.md", "subject", "created")])
    assert {1, 2, 3, 4} <= verdict.rules()
