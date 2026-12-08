---
name: cxo-sdlc
description: SDLC with Codex in the build seats (Codex designs, implements and tests; Claude reviews). Claude Code only; needs the sdlc plugin. Use only when the user says "use CXO-SDLC" or invokes this skill directly.
argument-hint: <task description>
---

# CXO-SDLC

The same process as the `sdlc` skill, with a different agent in each seat. Load the `sdlc:sdlc` skill with the Skill tool and follow its steps 0 to 9 and its Report exactly, with the substitutions below. If the Skill call fails, tell the user to install the `sdlc` plugin. Everything not mentioned here (when to send feedback, verdict rounds, gates, commit and deploy rules) is unchanged. This skill runs only in Claude Code, on the balanced tier at the main-session effort in the `sdlc` table, like the `sdlc` orchestrator.

## Agents

<!-- BEGIN GENERATED: seats (edit src/config.toml, then run scripts/sdlc_build.py) -->
| Steps | Agent | Runs on | Launch |
|---|---|---|---|
| 1, 3 | `sdlc-designer` | Codex, `gpt-6.2-sol`, high | `codex-role.py` |
| 2, 3 | `design-reviewer` | Claude Code, `sdlc:design-reviewer`, `opus`, high | `Agent` |
| 4, 6 | `implementer` | Codex, `gpt-6.1-terra`, high | `codex-role.py` |
| 5, 8 | `code-reviewer` | Claude Code, `sdlc:code-reviewer`, `opus`, high | `Agent` |
| 7 | `sdlc-tester` | Codex, `gpt-6.1-terra`, high | `codex-role.py` |
<!-- END GENERATED: seats -->

- **Claude agents:** launch them exactly as the `sdlc` skill says for Claude Code.
- **Codex agents:** the role files in this skill's `roles/` folder (generated from the sdlc plugin's sources) set the model, effort and instructions, so the Codex implementer follows the same coding standards.

## Running a Codex agent

Keep one run directory per task, `<scratchpad>/cxo-sdlc/<task-slug>/`, with one subdirectory per Codex agent.

1. Write the brief (or the feedback, verbatim) to a new file such as `<run>/sdlc-designer/brief-1.md`. It holds everything the `sdlc` skill says to pass that agent.
2. Run it with Bash, `run_in_background: true`, `timeout: 7200000`:
   ```bash
   python3 "${CLAUDE_SKILL_DIR}/scripts/codex-role.py" <role> --cd <repo> --out-dir <run>/<role> --prompt-file <file> [--add-dir <dir>] [--resume]
   ```
   - `--resume` sends the file to the same Codex session (steps 3, 6, 7, 8; including the tester's reruns). Without it a new session starts and replaces the saved `thread_id`, so use it only for the agent's first brief.
   - Give `--add-dir` for each directory outside the repo the agent must write to, such as the design file's directory when it lives in the scratchpad. Pass it again on every resume.
3. Wait for the completion notification; don't poll. The output's first line names the model, sandbox, thread and exit code, and the rest is the agent's report. Use the report as you would a Claude agent's.

Codex runs with `approval_policy="never"` in the `workspace-write` sandbox, which has no network. If the implementer or tester reports that it needs network or a write outside its directories (installing a package, for example), do that step yourself if the repo rules allow it, then resume it.

If a Codex run exits non-zero or writes no report, read the end of `<run>/<role>/events.jsonl` and tell the user what failed. Retry once if it looks transient. Never switch the seat to a Claude agent without the user's OK.

## Report

Add one line to the `sdlc` report: which seats ran on Codex, with their thread ids.
