#!/usr/bin/env python3
"""Measure tokens per agent role for Claude Code sessions that ran the SDLC skill.

A session directory (under ~/.claude/projects/<project>/) holds subagents/*.meta.json and
subagents/*.jsonl, one pair per agent instance; the main session's own transcript is
<session>.jsonl, next to or inside the directory. Each assistant message id is counted once.

    measure_run.py SESSION_DIR [SESSION_DIR ...] [--json] [--tool-tally]

Roles are the agents' types with any "sdlc:" prefix removed, plus "(main)" for the orchestrator.
Cost is an input-token equivalent: output and cache writes cost more than plain input, cache
reads far less (the published price ratios).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Input-token-equivalent weights. These are the published Claude price ratios; change them
# only when pricing changes.
WEIGHT_INPUT = 1.0
WEIGHT_CACHE_WRITE = 1.25
WEIGHT_CACHE_READ = 0.1
WEIGHT_OUTPUT = 5.0

BIG_RESULT_CHARS = 8000  # a tool result longer than this stays in context for every later turn
PLUGIN_PREFIX = "sdlc:"
MAIN_ROLE = "(main)"
INSTRUCTION_FILES = frozenset({"CLAUDE.md", "AGENTS.md"})
META_SUFFIX = ".meta.json"
SUBAGENTS_DIR = "subagents"


@dataclass
class Instance:
    """What one transcript (a subagent instance, or the main session) used."""

    role: str
    turns: int = 0
    fresh_in: int = 0
    cache_read: int = 0
    out: int = 0
    first_context: int = 0
    context_sum: int = 0
    brief_chars: int = 0
    relay_chars: int = 0
    big_results: int = 0
    big_result_chars: int = 0
    instruction_reads: int = 0
    tools: Counter = field(default_factory=Counter)
    cache_write: int = 0
    plain_in: int = 0

    @property
    def cost(self) -> float:
        return (WEIGHT_INPUT * self.plain_in + WEIGHT_CACHE_WRITE * self.cache_write
                + WEIGHT_CACHE_READ * self.cache_read + WEIGHT_OUTPUT * self.out)


@dataclass(frozen=True)
class RoleSummary:
    role: str
    instances: int
    turns: int
    fresh_in: int
    cache_read: int
    out: int
    first_context_mean: float
    context_per_turn_mean: float
    brief_chars: int
    relay_chars: int
    big_results: int
    big_result_chars: int
    instruction_reads: int
    cost: float
    tools: dict


def _message_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _result_chars(content: object) -> int:
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        return sum(len(b.get("text", "")) for b in content if isinstance(b, dict))
    return 0


def _events(path: Path) -> Iterator[dict]:
    for line in path.read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            yield event


def _add_usage(inst: Instance, usage: dict) -> None:
    plain, write = usage.get("input_tokens", 0), usage.get("cache_creation_input_tokens", 0)
    read = usage.get("cache_read_input_tokens", 0)
    inst.turns += 1
    inst.plain_in += plain
    inst.cache_write += write
    inst.fresh_in += plain + write
    inst.cache_read += read
    inst.out += usage.get("output_tokens", 0)
    if inst.turns == 1:
        inst.first_context = plain + write + read
    inst.context_sum += plain + write + read


def _count_tool_uses(inst: Instance, content: list, seen_tools: set[str]) -> None:
    for block in content:
        if not (isinstance(block, dict) and block.get("type") == "tool_use"):
            continue
        if block.get("id") in seen_tools:
            continue
        seen_tools.add(block.get("id"))
        inst.tools[block.get("name", "?")] += 1
        path = (block.get("input") or {}).get("file_path", "")
        if block.get("name") == "Read" and Path(str(path)).name in INSTRUCTION_FILES:
            inst.instruction_reads += 1


def _count_user(inst: Instance, event: dict, is_subagent: bool, first_text_seen: list[bool]) -> None:
    if event.get("isMeta"):
        return
    content = (event.get("message") or {}).get("content")
    results = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"] \
        if isinstance(content, list) else []
    for block in results:
        size = _result_chars(block.get("content"))
        if size > BIG_RESULT_CHARS:
            inst.big_results += 1
            inst.big_result_chars += size
    if results or not is_subagent:
        return
    text = _message_text(content)
    if not text:
        return
    if not first_text_seen[0]:
        first_text_seen[0] = True
        inst.brief_chars = len(text)
    else:
        inst.relay_chars += len(text)


def measure_transcript(path: Path, role: str, is_subagent: bool) -> Instance:
    inst = Instance(role=role)
    seen_messages: dict[str, dict] = {}
    seen_tools: set[str] = set()
    first_text_seen = [False]
    for event in _events(path):
        message = event.get("message") or {}
        if event.get("type") == "assistant":
            content = message.get("content")
            if isinstance(content, list):
                _count_tool_uses(inst, content, seen_tools)
            message_id = message.get("id")
            usage = message.get("usage") or {}
            if message_id in seen_messages:
                # streaming repeats a message's usage; only output tokens can still grow
                grown = usage.get("output_tokens", 0) - seen_messages[message_id].get("output_tokens", 0)
                inst.out += max(grown, 0)
                seen_messages[message_id]["output_tokens"] = max(
                    usage.get("output_tokens", 0), seen_messages[message_id].get("output_tokens", 0))
                continue
            seen_messages[message_id] = dict(usage)
            _add_usage(inst, usage)
        elif event.get("type") == "user":
            _count_user(inst, event, is_subagent, first_text_seen)
    return inst


def find_main_transcript(session_dir: Path) -> Path | None:
    name = f"{session_dir.name}.jsonl"
    for candidate in (session_dir / name, session_dir.parent / name):
        if candidate.is_file():
            return candidate
    inside = sorted(p for p in session_dir.glob("*.jsonl") if p.is_file())
    return inside[0] if len(inside) == 1 else None


def role_of(meta_path: Path) -> str:
    meta = json.loads(meta_path.read_text())
    agent = str(meta.get("agentType", "?"))
    return agent[len(PLUGIN_PREFIX):] if agent.startswith(PLUGIN_PREFIX) else agent


def measure_session(session_dir: Path) -> list[Instance]:
    instances = []
    main = find_main_transcript(session_dir)
    if main:
        instances.append(measure_transcript(main, MAIN_ROLE, is_subagent=False))
    for meta in sorted((session_dir / SUBAGENTS_DIR).glob(f"*{META_SUFFIX}")):
        transcript = meta.with_name(meta.name[:-len(META_SUFFIX)] + ".jsonl")
        if transcript.is_file():
            instances.append(measure_transcript(transcript, role_of(meta), is_subagent=True))
    return instances


def summarize(instances: Iterable[Instance]) -> list[RoleSummary]:
    by_role: dict[str, list[Instance]] = defaultdict(list)
    for inst in instances:
        by_role[inst.role].append(inst)
    summaries = []
    for role, group in by_role.items():
        turns = sum(i.turns for i in group)
        tools: Counter = Counter()
        for inst in group:
            tools.update(inst.tools)
        summaries.append(RoleSummary(
            role=role, instances=len(group), turns=turns,
            fresh_in=sum(i.fresh_in for i in group), cache_read=sum(i.cache_read for i in group),
            out=sum(i.out for i in group),
            first_context_mean=sum(i.first_context for i in group) / len(group),
            context_per_turn_mean=sum(i.context_sum for i in group) / turns if turns else 0.0,
            brief_chars=sum(i.brief_chars for i in group), relay_chars=sum(i.relay_chars for i in group),
            big_results=sum(i.big_results for i in group),
            big_result_chars=sum(i.big_result_chars for i in group),
            instruction_reads=sum(i.instruction_reads for i in group),
            cost=sum(i.cost for i in group), tools=dict(tools.most_common()),
        ))
    return sorted(summaries, key=lambda s: s.role)


def format_table(summaries: list[RoleSummary]) -> str:
    header = (f"{'role':18}{'n':>4}{'turns':>7}{'fresh_in':>11}{'cache_read':>12}{'out':>9}"
              f"{'first_ctx':>10}{'ctx/turn':>10}{'brief_ch':>10}{'relay_ch':>10}"
              f"{'big_res':>8}{'big_ch':>10}{'md_reads':>9}{'cost_eq':>12}")
    rows = [header]
    for s in summaries:
        rows.append(f"{s.role:18}{s.instances:>4}{s.turns:>7}{s.fresh_in:>11}{s.cache_read:>12}{s.out:>9}"
                    f"{s.first_context_mean:>10.0f}{s.context_per_turn_mean:>10.0f}{s.brief_chars:>10}"
                    f"{s.relay_chars:>10}{s.big_results:>8}{s.big_result_chars:>10}{s.instruction_reads:>9}"
                    f"{s.cost:>12.0f}")
    return "\n".join(rows)


def format_tool_tally(summaries: list[RoleSummary]) -> str:
    lines = ["", "tool uses per role:"]
    for s in summaries:
        tally = ", ".join(f"{name} {count}" for name, count in s.tools.items()) or "none"
        lines.append(f"  {s.role}: {tally}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("session_dirs", nargs="+", type=Path)
    parser.add_argument("--json", action="store_true", help="print the summaries as JSON")
    parser.add_argument("--tool-tally", action="store_true", help="also print tool_use names per role")
    args = parser.parse_args(argv)
    instances = [inst for d in args.session_dirs for inst in measure_session(d)]
    summaries = summarize(instances)
    if args.json:
        print(json.dumps([asdict(s) for s in summaries], indent=2))
    else:
        print(format_table(summaries))
        if args.tool_tally:
            print(format_tool_tally(summaries))
    return 0


if __name__ == "__main__":
    sys.exit(main())
