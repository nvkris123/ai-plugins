---
name: request
description: Non-interactive entry point for a brain write sent by the brain coordinator. Use only when the prompt carries a coordinator request JSON block (skill_input_version). Saves a fact or applies a correction to this brain's wiki by editing files in the current directory, then ends with one JSON block. It never asks questions, never runs commands, and never commits or pushes.
---

# request

**Turn one coordinator request into a set of wiki edits plus one JSON verdict, with nobody to ask. The coordinator checks the edits, commits them and publishes them; this skill only edits files.**

## The short version

1. Read the request JSON in the prompt. Never use the clock: `local_date` is the date.
2. Read `CLAUDE.md` in full, then `wiki/index.md`.
3. Work out the subject. If it is ambiguous or this brain would not save it, stop with no edits and say `needs_clarification` or `refused`.
4. **Save:** follow `ingest` steps 3, 5, 6 and 7 without the discussion. **Correct:** change the cited pages.
5. Update the index for every new page and append exactly one log entry.
6. End the reply with one fenced `json` block and nothing after it.

## The request JSON

```json
{"skill_input_version": 1, "request_id": "...", "revision": 1, "destination": "family",
 "operation": "save|correct", "words": "...", "requester": "...",
 "attribution": {"name": "Vinay", "basis": "household_fallback"},
 "captured_at": "...", "local_date": "2026-12-03", "time_zone": "America/Chicago",
 "evidence": null, "prior": null, "clarification": null}
```

- `words` is what the person said. It is the instruction.
- `attribution.name` is who to cite, in the brain's own citation form for that person. `basis` records the supplied attribution method.
- `local_date` is the date for citations, `created`/`updated` frontmatter and the log header. **Never read the clock.**
- `evidence` (optional): `provenance` is `speaker_statement` (the person said it) or `research_summary` (an assistant found it; cite `sources[]`), `text` is the statement itself.
- `prior` (corrections only): `answer` is what the person was told and `cited_paths` are the pages it came from. Those pages are what to change.
- `clarification` is present only on a continuation: `{question, options, answer}`. Treat `answer` as the resolved ambiguity and do not ask again about it.
- `request_id` goes into the log entry. `revision` above 1 means a continuation.

## Hard rules

- Edit only inside the current directory. **Never delete or rename** anything.
- Never touch `raw/` except to create new files under `raw/notes/`.
- Never touch paths the brain's `CLAUDE.md` marks as generated or protected.
- Don't use git, don't change reminders or calendars, don't fetch anything, don't ask anyone.
- New pages use kebab-case ASCII names ending in `.md`, are unique across the wiki, and carry `created` and `updated` set to `local_date`.
- Never remove `sensitive: true`. Never add `![[...]]`.

## Procedure

1. **Read.** `CLAUDE.md` in full, then `wiki/index.md`, then the pages the request names or implies.
2. **Resolve the subject.** If `words` fits more than one page, or the request is not something this brain's policy saves, stop with no edits. Return `needs_clarification` with a question of at most 300 characters and at most 5 options, or `refused` with a short reason.
3. **Save.** Follow `ingest` steps 3, 5, 6 and 7 non-interactively.
   - Cite the provenance in the brain's own form for the attributed person.
   - For `research_summary`, cite the given `sources[]`.
   - A substantial statement first becomes a new `raw/notes/<local_date>-<topic>.md`, then a source page under `wiki/sources/`.
4. **Correct.** Change the page or pages in `prior.cited_paths` (or the subject named in `evidence`, or resolved from `words`).
   - Apply the brain's contradiction rule from its `CLAUDE.md`.
   - Update related pages and every page with `derived: true` whose `derived_from` includes a page you changed.
5. **Index.** Add a one-line entry for every new page. Never remove an entry.
6. **Log.** Append exactly one entry at the end of `wiki/log.md`, starting on a new line:

   ```
   ## [<local_date>] note | <title>
   - Via request <request_id>, <attribution.name> (<attribution.basis>)
   ```

   Use `ingest` instead of `note` when a source page was created.
7. **Reply.** Finish with exactly one fenced `json` block and nothing after it (see below).

## Roles in `changes`

| Role | Use for |
|---|---|
| `subject` | The page the request is about |
| `related` | Another page updated because of it |
| `derived` | A page with `derived: true` rebuilt from changed pages |
| `source` | A page under `wiki/sources/` or a file under `raw/notes/` |
| `index` | `wiki/index.md` |
| `log` | `wiki/log.md` |

`action` is `created` for a new file and `updated` for an existing one. Declare every file you changed, and only those.

## The JSON block

```json
{"status": "candidate|needs_clarification|refused", "question": null, "options": null, "reason": null,
 "changes": [{"path": "...", "role": "subject|related|derived|source|index|log", "action": "created|updated"}],
 "summary": "<= 200 chars, one line, never empty>"}
```

- `summary` is required for every status: one line, at most 200 characters, no tabs or line breaks. For a clarification it is the short form of the question, such as "Which pier?".
- `options` holds at most 5 entries, each non-blank and unique, at most 100 characters.
- The `null`s are this block's own convention; the coordinator drops them when it builds a receipt.
- `needs_clarification` and `refused` leave **no** edits and an empty `changes`.

### Example: candidate

```json
{"status": "candidate", "question": null, "options": null, "reason": null,
 "changes": [
  {"path": "wiki/lantern-pier.md", "role": "subject", "action": "updated"},
  {"path": "wiki/visit-times.md", "role": "related", "action": "updated"},
  {"path": "wiki/log.md", "role": "log", "action": "updated"}],
 "summary": "Corrected Lantern Pier's opening time to nine."}
```

### Example: needs_clarification

```json
{"status": "needs_clarification", "question": "Lantern Pier or Star Pier?",
 "options": ["Lantern Pier", "Star Pier"], "reason": null, "changes": [], "summary": "Which pier?"}
```

### Example: refused

```json
{"status": "refused", "question": null, "options": null,
 "reason": "This brain does not store calendar events.", "changes": [],
 "summary": "This brain does not save calendar events."}
```
