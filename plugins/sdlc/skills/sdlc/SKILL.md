---
name: sdlc
description: Multi-agent SDLC for one task. Separate subagents design, review the design, implement, review the code and test; then commit, push and deploy. Use only when the user says "use SDLC" or invokes this skill directly, never for an ordinary build request.
argument-hint: <task description>
---

# SDLC

You orchestrate from the main session, because subagents can't spawn subagents. Run the steps in order and wait for each agent to finish before starting the next. The task is the user's request (`$ARGUMENTS` in Claude Code).

The orchestrator relays and gates; it doesn't judge design or code on its own. Run the main session on the model and effort given under Agents. Judgment calls go back to the reviewers (steps 3 and 8). Reviewers label each finding required or optional; follow those labels rather than ruling on findings yourself, and if a finding has no label, ask the reviewer that raised it.

## Agents

<!-- BEGIN GENERATED: agents (edit src/config.toml, then run scripts/sdlc_build.py) -->
Antigravity models by tier:
- **design:** Antigravity `pro` (Argon).
- **strong:** Antigravity `pro` (Argon).
- **balanced:** Antigravity `inherit` (Gemini 4 Hydrogen or Claude Sonnet 5.5; `inherit` runs on the main session's model and effort).

**Main session:** Claude Code `fable`, medium effort; Codex `gpt-6.1-terra`, high effort; Antigravity balanced tier, high effort.

| Steps | Agent | Claude Code (subagent_type, model, effort) | Codex (model, effort) | Antigravity (Model) |
|---|---|---|---|---|
| 1, 3 | `sdlc-designer` | `sdlc:sdlc-designer`, `opus`, high | `gpt-6.3-astra`, high | `pro` |
| 2, 3 | `design-reviewer` | `sdlc:design-reviewer`, `opus`, high | `gpt-6.3-astra`, high | `pro` |
| 4, 6 | `implementer` | `sdlc:implementer`, `sonnet`, high | `gpt-6.2-sol`, high | `inherit` |
| 5, 8 | `code-reviewer` | `sdlc:code-reviewer`, `opus`, high | `gpt-6.2-sol`, high | `pro` |
| 7 | `sdlc-tester` | `sdlc:sdlc-tester`, `sonnet`, high | `gpt-6.1-terra`, high | `inherit` |
<!-- END GENERATED: agents -->

- **Claude Code:** launch with `Agent` using the table's `subagent_type` (the `sdlc:` prefix is required; the steps below use bare names), `model`, `effort`, and `run_in_background: false`. Send feedback with `SendMessage` to the agent's id; if it's deferred, load it with ToolSearch `select:SendMessage`.
- **Codex:** launch with `spawn_agent` (`agent_type` is the Agent column; fresh context: `fork_context: false`, or `fork_turns: "none"` on multi-agent v2), then `wait_agent` with a long timeout. The role file (`$CODEX_HOME/agents/<agent>.toml`) sets the model and effort, so don't override them. If `spawn_agent` lists none of these roles, stop and tell the user to run the plugin's `scripts/sdlc_build.py install-codex`. On multi-agent v2, use `followup_task` to resume the same agent and `wait_agent` for its result. On older hosts, use `send_input` and `wait_agent`, resuming the agent first if necessary. Keep both design agents available until they agree. Close agents after their last step if the host supports it.
- **Antigravity:** run the main session on a balanced-tier model, so the balanced agents run on it; the designer and both reviewers use the strong tier's `Model`. Launch each agent with `invoke_subagent` (`TypeName` is the Agent column, `Role`, `Prompt`, `Model` from the table), then end your turn and wait for its completion message (don't poll). Send feedback in steps 3, 6, 7 and 8 with `send_message` (`Recipient: <conversationId>`, `Message`) to resume the same subagent.

Feedback always goes back to the agent that did the work, never to a new one. Questions for a verdict (steps 3 and 8) go back to the reviewer that raised the point, or that reviewed that stage.

## 0. Set up

- Read the repo's CLAUDE.md, AGENTS.md or GEMINI.md and any memory that applies. Note where designs live, the test command, doc-update rules, git rules and any deploy step.
- Pick the design file path:
  - If the repo keeps design notes (for example a `docs/design/` folder), follow its convention; the design is then committed with the code.
  - Otherwise use `<scratchpad>/sdlc/<task-slug>/design.md` (in Antigravity, `<appDataDir>/brain/<conversation-id>/scratch/sdlc/<task-slug>/design.md`), or `/tmp/sdlc/<task-slug>/design.md` if there is no scratchpad. That copy isn't committed.
- Run `git status` and note files that were already dirty; they aren't part of this task.
- Track steps 1 to 9 in a task list or plan.

## 1. Design

Launch `sdlc-designer` with:
- the task in the user's own words
- the repo path (and target subproject path in a multi-project repo) and the design file path
- the repo rules that matter

Don't suggest a solution.

## 2. Design review

Launch `design-reviewer` with the task in the user's own words, the design file path and the code it touches. Don't summarise the design for it. Ask for an explicit verdict on the current document and any required or optional findings.

Run the review and revision loop below even when the user asks for design and review only. In that case, finish with the agreed design and any requested handoff, such as saving artifacts, queuing or committing the design. Skip implementation and deployment.

## 3. Revise the design until both agents agree

1. Send the review, user feedback and any answers verbatim to the same designer. Have the designer check each finding against the task and code, revise the document, and explain any disagreement with evidence. Read the revision and its cumulative **Review changes**. Keep optional suggestions as follow-ups unless the user adopts them.
2. Send the designer's reply verbatim and the current document back to the same reviewer. Ask it to verify fixes, rule on disputed findings and check new changes. Relay its verdict to the designer. Repeat for every remaining required finding or substantive change. If the first review is clean, confirm the designer agrees without requiring an empty edit.
3. Proceed only when both agree on the same revision, the reviewer explicitly clears it and no required finding is open. The orchestrator never settles a disputed finding. If a product decision belongs to the user, or the same disagreement recurs without new evidence or a plausible next check, ask the user the specific question and resume the pair with the answer.

## 4. Implement

Launch `implementer` with:
- the design file path
- the repo rules, the exact build and test commands, and the files it must not touch

## 5. Code review

Launch `code-reviewer` with the task in the user's own words (plus any answers or feedback the user gave since), the design file path and how to get the diff: `git diff`, plus any new untracked files by name.

## 6. Fix the code

Send the review to the implementer verbatim. Ask it to fix every required finding, leave the optional ones and any note about the design, and rerun the tests. If the fixes added new logic or files, repeat step 5 once.

## 7. Test

Launch `sdlc-tester` with the task in the user's own words (plus any answers or feedback the user gave since), the design file path, how to get the diff and the suite command.
- If it reports a code bug, send the failure to the implementer, then ask the tester to rerun.
- After two failed rounds, stop and tell the user.

## 8. Check, commit, push

1. Compare the diff with the design: everything designed is built, nothing extra was added, and every deviation is explained. Check it against `coding-standards.md` in this skill's folder (repo rules override it). List each mismatch you find, but don't rule on it yourself: send the list to `code-reviewer` (the same agent) for a verdict and a label on each, then send the ones it labels required to the implementer as in step 6. If you find none, say so and go on.
2. Run the full suite yourself on the exact tree you will commit. If anything fails, don't commit: fix it through the implementer, or tell the user.
3. Include the doc updates the repo rules require (design note, decision log, task status) in the same commit.
4. Stage this task's files by path, never with `git add -A`.
5. Commit in the repo's message style, with any attribution lines the session or repo rules ask for.
6. Rebase onto the remote if it has moved on, then push. If there is no remote, or the repo rules say not to push, say so.

## 9. Deploy

If the repo rules or the design name a deploy step (for example restarting a service and checking its log for a ready line), run it and confirm it worked.
- Don't do anything the repo rules say needs the user's OK first.
- Don't touch targets the user hasn't named.
- If there is no deploy step, say "no deploy step".

## Report

End with a short report:
- what the design review found and what changed because of it, and its optional findings, as follow-ups
- what the code review found and what changed because of it, its optional findings, as follow-ups, and any note that the design could be simpler
- any other follow-ups an agent reported, such as hardening it didn't build
- the tests changed or added, and the suite's pass/fail counts
- the commit hash and push result
- the deploy result

Say plainly if any step was skipped or failed.
