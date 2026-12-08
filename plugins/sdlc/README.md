# sdlc

**A multi-agent software-development lifecycle for one task: separate subagents design it, review the design, implement it, review the code and test it; then the main session commits, pushes and deploys.** One skill and five subagents, for Claude Code, Codex and Antigravity.

## The short version

- The skill `sdlc` is the orchestrator. It relays between agents and gates each step; it doesn't judge design or code itself.
- Five agents do the work: `sdlc-designer`, `design-reviewer`, `implementer`, `code-reviewer`, `sdlc-tester`. Reviewers are read-only.
- Invoke it by saying "use SDLC" (for example "use SDLC and execute the task"), or by calling the skill directly. It is never used for an ordinary build request.
- Every model and effort choice lives in [`src/config.toml`](src/config.toml), as a **strong** tier (design and reviews) and a **balanced** tier (implementing and testing). Nothing else names a model.
- The agents follow the repo's own `CLAUDE.md` or `AGENTS.md` first. The coding standards in [`skills/sdlc/coding-standards.md`](skills/sdlc/coding-standards.md) are defaults that a repo's rules override.

## Install

### Claude Code

```bash
claude plugin marketplace add nvkris123/ai-plugins
claude plugin install sdlc@ai-plugins
```

The skill is `sdlc:sdlc`; the agents are `sdlc:sdlc-designer`, `sdlc:design-reviewer`, `sdlc:implementer`, `sdlc:code-reviewer` and `sdlc:sdlc-tester`. Install a plugin from one marketplace only: if the same plugin is also installed from a development marketplace, Claude Code loads one of them.

### Codex

```bash
codex plugin marketplace add nvkris123/ai-plugins
codex plugin add sdlc@ai-plugins
python3 plugins/sdlc/scripts/sdlc_build.py install-codex     # from a clone of this repo
```

Roles aren't part of Codex plugins, so `install-codex` copies the five role files into `$CODEX_HOME/agents` (default `~/.codex/agents`). Run it again after every install or update of the plugin. It replaces only files this build wrote and refuses any other file with the same name; `--force` overrides that. The agents are `sdlc-designer` and the like, without a prefix, and the skill is `sdlc:sdlc`.

### Antigravity

```bash
python3 plugins/sdlc/scripts/sdlc_build.py install-antigravity     # from a clone of this repo
```

This builds `~/.gemini/config/plugins/sdlc/` (a manifest plus links to this plugin's agents and skill) and leaves any `rules/` folder there alone. The links point into the clone, so a `git pull` updates it.

## Layout

```text
.claude-plugin/plugin.json          # Claude Code manifest
.codex-plugin/plugin.json           # Codex manifest, same skills/
src/config.toml                     # the only place for model, effort and tier choices
src/agents/<agent>.md               # the five role texts (edit these)
skills/sdlc/SKILL.md                # the orchestrator; its agent table is generated
skills/sdlc/coding-standards.md     # the coding standards, expanded into three of the agents
agents/                             # generated: Claude Code agents
codex/agents/                       # generated: Codex roles
antigravity/agents/                 # generated: Antigravity subagents
scripts/sdlc_build.py               # build | check | install-codex | install-antigravity
scripts/measure_run.py              # tokens per agent for a Claude Code session
```

The generated files are committed, so a marketplace install works without running anything.

## Editing

Edit only `src/agents/*.md`, `src/config.toml`, `skills/sdlc/SKILL.md` outside its generated block, and `skills/sdlc/coding-standards.md`. Then, from a clone of this repo:

```bash
python3 plugins/sdlc/scripts/sdlc_build.py build      # regenerate everything
python3 plugins/sdlc/scripts/sdlc_build.py check      # exit 1 and list stale files
python3 -m unittest discover -s tests/sdlc -v         # the suite
```

The build fails, names the key and writes nothing if the config or a source is wrong. A hand-edited generated file is reported by `check` and overwritten by `build`.

### Changing a model or effort

Edit `src/config.toml`, then run `build`. Hand-written text speaks only of tiers, and a test fails if a model name or label turns up in it. Antigravity reads the working tree through its links, and so does Claude Code when the plugin comes from a local folder marketplace (a git-sourced marketplace needs `claude plugin update`). Codex copies the roles and caches the plugin, so on a machine that has installed them also run:

```bash
python3 plugins/sdlc/scripts/sdlc_build.py install-codex --refresh-plugin
```

`--refresh-plugin` also runs `codex plugin add sdlc@ai-plugins`; it is skipped if `codex` isn't on `PATH`.

## The coding standards

`coding-standards.md` holds five defaults (small functions, enums over bare strings, named constants, dataclasses over dicts, `frozenset` for groups). The build puts them at the end of `sdlc-designer`, `implementer` and `code-reviewer`; the orchestrator reads the same file in step 8. They apply to code the task adds or changes, and a repo's `CLAUDE.md` or `AGENTS.md` overrides them.

## Measuring a run

```bash
python3 plugins/sdlc/scripts/measure_run.py <session-dir> [<session-dir> ...] [--json] [--tool-tally]
```

Each session directory is one under `~/.claude/projects/<project>/`. The script reports, per agent role and for the main session: instances and turns, fresh input, cache reads and output tokens, first-turn and mean context, brief and relay sizes, large tool results, reads of `CLAUDE.md` or `AGENTS.md`, and an input-token-equivalent cost. `--tool-tally` lists the tools each role called, which is how to check that an agent's `tools:` list still covers what it uses.

## Notes

- `implementer` and `sdlc-tester` have an explicit `tools:` list. A subagent with no list inherits every tool in the session, which adds a large fixed cost to every turn. If an agent needs another tool, add it to the list in `src/agents/<agent>.md`.
- A design file is written outside the repo unless the repo keeps design notes; the skill picks the path in step 0.

License: [PolyForm Noncommercial 1.0.0](../../LICENSE).
