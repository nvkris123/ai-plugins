# second-brain

**Skills and a subagent that turn Claude Code or Codex into a disciplined second-brain wiki maintainer, shared by every brain repo instead of copied into each one.**

## The short version

- Ships four skills — `ingest`, `query`, `lint`, `move` — plus the `wiki-researcher` subagent.
- Ships in the [`ai-plugins`](../../README.md) marketplace as `second-brain@ai-plugins`; `skills/` and `agents/` sit at the plugin root.
- One `skills/` directory serves **both** Claude Code and Codex, via parallel manifests. No mirroring.
- Queries save important new findings with evidence. Project instructions extend that behavior to ordinary conversations and investigations. Existing brains need a [one-time upgrade](#upgrade-existing-brains).
- [`second-brain-setup-instructions.md`](second-brain-setup-instructions.md) generates `CLAUDE.md` for Claude Code, `AGENTS.md` for Codex, or both.
- To spin up a brain from nothing, see [Start a new second brain](#start-a-new-second-brain).

## Layout

```
.claude-plugin/plugin.json        # Claude Code manifest
.codex-plugin/plugin.json         # Codex manifest, same skills/
skills/{ingest,query,lint,move}/SKILL.md
skills/move/move-page.py          # relocates a page and rewrites inbound wikilinks
agents/wiki-researcher.md
commands/{ingest,query,lint,move}.md
second-brain-setup-instructions.md  # project instructions for new brains
scripts/upgrade_findings.py         # migrate existing project instructions
```

## Start a new second brain

Four steps. The plugin gives you the verbs — `ingest`, `query`, `lint`, `move`. Step 3 is
what makes it *your* brain, and it's the one that isn't a copy-paste.

### 1. Create the folder

```bash
mkdir -p ~/Documents/brains/my-brain && cd $_ && git init -q
```

That's all you make by hand. Step 3 creates `raw/`, `wiki/`, `index.md`, and
`log.md` for you.

Make it a git repo, though. Pages get moved and links get rewritten in bulk later,
and git is what makes that recoverable.

### 2. Install the plugin

**Codex**. [Register the marketplace](../../README.md#codex) once on the machine
that runs Codex. Then install Second Brain from `/plugins` or run the command below.

```bash
codex plugin add second-brain@ai-plugins
```

**Claude Code**. Use project scope in each brain.

From inside the new brain, point it at the marketplace:

```bash
claude plugin marketplace add https://github.com/nvkris123/ai-plugins.git --scope project
```

Then enable it:

```bash
claude plugin install second-brain@ai-plugins --scope project
```

If you edit the plugin itself, add your local clone instead —
`claude plugin marketplace add path-to-repo/ai-plugins --scope project` — so edits
can be tested locally (see [Editing](#editing)). The marketplace is named `ai-plugins` either
way, and a machine has one registration per name, so this switches every project
on the machine to the local clone.

`--scope project` on both is what matters. It writes `extraKnownMarketplaces` and
`enabledPlugins` into the brain's own `.claude/settings.json`, so the skills load in
this brain and nowhere else, and a fresh clone resolves the plugin with no
user-level setup. Nothing to hand-edit.

Check it worked — run this **from inside the brain**, since project scope reads as
disabled anywhere else:

```bash
claude plugin list
```

### 3. Generate project instructions

Start Claude Code or Codex **inside the new brain folder** and give it:

> Read `path-to-repo/ai-plugins/plugins/second-brain/second-brain-setup-instructions.md`
> and follow the "Your task" section at the end for this repo. Set it up for both Claude Code and Codex.

It will ask what the brain is *for* before writing anything. That question is
deliberate: the answer shapes the `index.md` groupings, which is the one thing that
can't be templated. Have an answer ready — roughly, what subjects this brain covers,
which people and organizations recur, and what you'll want to ask it later.

Name just one host if that's all you use. Setup writes the project instructions,
then builds `raw/` and `wiki/` with `index.md` and `log.md`. Start a fresh session.

### 4. Feed it

Put documents in `raw/` and use `$second-brain:ingest` in Codex or the following in Claude Code.

```
/second-brain:ingest raw/<filename>
```

Run `/lint` every so often once the wiki has a few dozen pages. To move or rename
a page, use `/move <old> <new>` — never `mv`, which breaks inbound links.

**On command names.** Plugin commands are always namespaced — `/second-brain:ingest`
— and Claude Code has no aliasing mechanism to shorten that. Step 3 therefore writes
four shims into the brain's `.claude/commands/`, giving you plain `/ingest`,
`/query`, `/lint`, and `/move`. Each is three lines and holds only a pointer to the plugin
skill, never a procedure, so it can't drift the way a copied `SKILL.md` would. Both
forms work.

You can also just ask in plain English — "ingest raw/statement.pdf" — since the
skills are model-invoked and their descriptions match those phrasings.

## Reading it (optional)

The link rules assume the wiki is read through
[`markdown-server`](https://github.com/nvkris123/open-code/tree/main/markdown-server),
which lives in the `open-code` repo and resolves `[[wikilinks]]` (exact path, then walk-up, then
basename). Point its content directory at the folder that holds your brains:

```bash
cd path-to-repo/open-code/markdown-server && npm install
CONTENT_DIR=~/Documents/brains npm start   # then open http://localhost:3000
```

Or set `contentDir` in `~/.config/markdown-server/config.json`. Any Markdown viewer
works for reading; only this one renders wikilinks as links.

## Upgrade existing brains

Version 1.2.0 changes the shared query skill. Each brain also needs a standing
rule for discoveries made outside a skill. Updating a plugin leaves existing
project files alone. Keep the brain's own filing, privacy and approval rules.

### Refresh each installed host

Once the new version is available in your marketplace, run the applicable
commands. For a local marketplace, update its checkout and skip the marketplace
refresh command. For a new install use step 2 instead.

```bash
# Codex, once per machine
codex plugin marketplace upgrade ai-plugins
codex plugin add second-brain@ai-plugins

# Claude Code, from each project-scoped brain
claude plugin marketplace update ai-plugins
claude plugin update second-brain@ai-plugins --scope project
```

### Update each brain once

From this marketplace checkout, use Python 3.8+ to preview the diff, apply
it after review and verify. Pass one or more brain roots. Use `--both` only
if a missing host file should become a relative symlink to the existing file.
Omit it on all three commands to update only the files already present.

```bash
upgrade=plugins/second-brain/scripts/upgrade_findings.py
python3 "$upgrade" --both /path/to/brain
python3 "$upgrade" --both --apply /path/to/brain
python3 "$upgrade" --both --check /path/to/brain
```

The tool updates recognized old wording and inserts the marked findings block
from the setup instructions near the top. It preserves existing links between
the two files and handles separate files individually. It never edits wiki
content, installs plugins, commits or pushes. Review the diff for local
exceptions and sync the instruction changes through the brain's usual workflow.

`--check` exits 0 for matching instructions, 1 for pending changes and 2 for
a review issue. It checks known patterns only. For custom rules, reconcile
the query wording by hand and copy the marked block from the setup instructions
in place of any equivalent custom paragraph. Keep intentional restrictions.
Check for local skill copies that shadow the plugin. A later `/lint` also
flags outdated guidance. For long files check Codex's
[`project_doc_max_bytes` limit](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
so local safeguards remain in context.

### Verify in fresh sessions

In a disposable brain on each host, ask a question whose answer requires
connecting two existing sources. Check that the new conclusion appears with
citations on the relevant page and once in the log. Repeat the question and
confirm there is no extra diff. Try an ordinary conversation without a command,
then a read-only request. The latter should leave all files unchanged.
On Codex CLI builds with `codex debug prompt-input`, check the rendered prompt
locally for “Save new findings during the same turn” and `second-brain:query`.
The prompt can include private project information.

## Optional: a `records/` layer

A brain with a feed (a source that keeps arriving, such as bills or orders) can add a top-level `records/` folder beside `raw/` and `wiki/`. A new brain does not get one; the brain's own migration creates it, and these skills never do.

- One CSV per table (UTF-8, a header row, RFC 4180 quoting); a `by_year` table splits into `records/<table>-<YYYY>.csv`, any other is `records/<table>.csv`.
- `records/tables.json` is the catalog: per table `about`, `page`, `columns`, `key`, `date_column`, `writers`, `by_year`. Every row has a `source` column.
- Code appends rows; an agent never edits `records/`. Wiki pages carry the meaning and name each table's path in code format.
- `query` cites rows as `per records/<table>.csv`; `lint` checks the catalog, headers, keys, and pages in a **Tables** group (T1-T5), skipped when there is no `records/`. `derived_from:` may name a table.
- Unlike a data file in `raw/` (filed once, never changed), a table grows as its feed arrives.

## Editing

Check the installed version and restart the host after [refreshing the plugin](#refresh-each-installed-host).
Run `python3 -m unittest discover -s tests/second-brain -v` from the marketplace root.

## What lives here versus in a brain

| Here | In the brain's `CLAUDE.md` or `AGENTS.md` |
|---|---|
| How to ingest, query, and lint | What the brain is *about* |
| Layout rules, link conventions, page shape | Domain rules, index groupings, sensitivity policy |

Anything true of every second brain belongs here. Anything true of one belongs there.
