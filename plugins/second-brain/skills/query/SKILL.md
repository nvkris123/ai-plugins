---
name: query
description: Answer substantive questions about a second-brain wiki with citations and save new, reusable findings in the wiki during the same turn. Use for /query or a question about the brain's contents.
---

# /query

**Answer from the wiki, with citations, in layers — and file the good answers back so they compound.**

## The short version

1. Read `wiki/index.md` first. Never answer from memory.
2. Read the relevant pages; follow wikilinks.
3. Answer in layers: the direct answer first, then support, then caveats.
4. Cite claims that need backing — not as decoration.
5. Save important new findings without a separate request. Skip writes when nothing new is worth keeping.

## Layout

```
./
├── CLAUDE.md and/or AGENTS.md
├── raw/                        # immutable sources; never write here
├── records/                    # optional: tables code appends (records/tables.json); never edit by hand
└── wiki/
    ├── index.md                # catalog — always start here
    ├── log.md                  # append-only history
    ├── <slug>.md               # subject pages — the default bucket
    ├── people/<slug>.md        # one page per human
    ├── sources/<slug>.md       # one page per thing read
    ├── desk/<slug>.md          # pages with a status or an expiry
    │   └── archived/<slug>.md  # retired desk pages
    └── assets/                 # non-markdown only
```

**Filing, in order:** is it a human → `people/`; is it your reading of one
thing read → `sources/`; does it have something to do on it or an expiry → `desk/`;
otherwise it goes loose in `wiki/`. **Never create a directory that isn't in the tree
above** — no `concepts/`, `topics/`, `entities/`, or `synthesis/`. `records/` is
created only by a brain's own migration, never by these skills.

**Links:** prefixed for foldered pages (`[[people/x]]`, `[[sources/y]]`, `[[desk/z]]`),
bare for root subject pages (`[[x]]`). Exact, case-sensitive filename match; pipe an
alias for prose (`[[people/jane-doe|Jane Doe]]`). Filenames must be unique across the
wiki. No `![[transclusion]]`.

## Procedure

**1. Read the index.** It's the catalog and it's cheap. Identify candidates.

**2. Read the pages.** Follow wikilinks aggressively — the wiki is small and dense, so the cost is low. If wiki coverage is thin, fall back to the `raw/` original the source page points at, and cite it explicitly (`per raw/<filename>`).

If the brain has a `records/` folder, for a row or a number, read `records/tables.json` and then the table, and cite it as `per records/<table>.csv`; the meaning still comes from the wiki page.

For questions touching 5+ pages, use **wiki-researcher** for the read pass when available and permitted. Otherwise read the pages yourself. The main agent handles any writes.

**3. Answer in layers.**

- The direct answer in one or two sentences.
- Then the supporting detail.
- Then caveats and uncertainty.

Don't restage the derivation chain or list every page consulted. Lead with the answer; the user should be able to stop after the first two sentences.

**4. Pick the right form.** Prose, a comparison table, a Mermaid diagram, a draw.io file, a chart, a deck. **If the answer is fundamentally about structure or sequence, draw it rather than describing it.**

**5. Be honest about gaps.** If the wiki doesn't answer the question, say what's missing rather than filling from training data. Suggest a page to create or a source to ingest.

**6. Surface contradictions.** If two pages disagree, name both rather than silently picking a winner.

**7. Save what you learned before finishing.** Does the evidence establish something new that will help with a future question or decision? Save it as part of this query without waiting for a separate request. A verified root cause or a new connection between sources qualifies. Skip recap, speculation, transient debugging details and duplicates. A lookup with no new insight changes nothing, including the log.

- Respect read-only and no-save requests, local save routes, protected files and approval requirements. Never edit `raw/` or `records/`. Never send sensitive information to an external service without permission. If a required save is blocked, say so.
- Update the relevant pages with the finding, its evidence and limitations. Identify inferences, preserve conflicting evidence and attribute only the user's own statements to the conversation. Create a page only when needed, following the filing rules above.
- For a page that can be rebuilt from other pages or tables, set `derived: true` and `derived_from: [...]` with the page slugs or `records/<table>.csv` paths.
- Update `wiki/index.md` if the catalog changes. Append one `note` to `wiki/log.md` for the saved findings. Follow any brain-specific log convention and avoid double logging an automatic save.

## Chat answers are not wiki pages

Wikilink syntax is for files. In a chat reply write plain names — "Jane Doe", not `[[people/jane-doe]]`. Mention a path only when the point is where the page lives.
