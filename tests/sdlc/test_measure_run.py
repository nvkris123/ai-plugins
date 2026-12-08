"""measure_run.py on a small synthetic session folder with known totals."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from sdlc_testlib import SDLC_ROOT, load_script

measure = load_script(SDLC_ROOT / "scripts" / "measure_run.py", "measure_run_under_test")

BIG_RESULT_SIZE = 9000  # characters; over the script's 8k threshold


def usage(plain: int, write: int, read: int, out: int) -> dict:
    return {"input_tokens": plain, "cache_creation_input_tokens": write,
            "cache_read_input_tokens": read, "output_tokens": out}


def assistant(message_id: str, use: dict, *tool_uses: tuple[str, str, dict]) -> dict:
    content = [{"type": "tool_use", "id": tid, "name": name, "input": args} for tid, name, args in tool_uses]
    return {"type": "assistant", "message": {"id": message_id, "usage": use, "content": content}}


def user_text(text: str, **extra) -> dict:
    return {"type": "user", "message": {"content": text}, **extra}


def tool_result(tool_id: str, size: int) -> dict:
    block = {"type": "tool_result", "tool_use_id": tool_id, "content": "x" * size}
    return {"type": "user", "message": {"content": [block]}}


def write_jsonl(path: Path, events: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n")


IMPLEMENTER = [
    user_text("BRIEF"),
    user_text("<system-reminder>ignore</system-reminder>", isMeta=True),
    assistant("m1", usage(10, 1000, 0, 50), ("t1", "Read", {"file_path": "/repo/CLAUDE.md"})),
    assistant("m1", usage(10, 1000, 0, 50), ("t2", "Bash", {"command": "ls"})),  # streamed duplicate
    tool_result("t1", BIG_RESULT_SIZE),
    tool_result("t2", 10),
    assistant("m2", usage(2, 0, 1010, 30), ("t3", "Bash", {"command": "ls"})),
    user_text("RELAYTEXT"),
    assistant("m3", usage(1, 0, 1020, 20)),
]
REVIEWER = [user_text("B"), assistant("r1", usage(5, 100, 0, 10))]
MAIN = [assistant("a1", usage(3, 500, 0, 20), ("u1", "Agent", {})),
        assistant("a2", usage(1, 0, 500, 10))]


def build_session(root: Path) -> Path:
    session = root / "sess"
    (session / "subagents").mkdir(parents=True)
    write_jsonl(root / "sess.jsonl", MAIN)  # the main transcript sits next to the folder
    for stem, agent_type, events in (("agent-a", "sdlc:implementer", IMPLEMENTER),
                                     ("agent-b", "design-reviewer", REVIEWER)):
        (session / "subagents" / f"{stem}.meta.json").write_text(json.dumps({"agentType": agent_type}))
        write_jsonl(session / "subagents" / f"{stem}.jsonl", events)
    return session


class MeasureRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.session = build_session(Path(self.tmp.name))
        self.summaries = {s.role: s for s in measure.summarize(measure.measure_session(self.session))}

    def test_roles_strip_the_plugin_prefix_and_include_main(self):
        self.assertEqual(set(self.summaries), {"implementer", "design-reviewer", "(main)"})

    def test_implementer_counts_each_message_once(self):
        s = self.summaries["implementer"]
        self.assertEqual((s.instances, s.turns), (1, 3))
        self.assertEqual((s.fresh_in, s.cache_read, s.out), (1013, 2030, 100))
        self.assertEqual(s.first_context_mean, 1010)
        self.assertAlmostEqual(s.context_per_turn_mean, (1010 + 1012 + 1021) / 3)
        self.assertEqual((s.brief_chars, s.relay_chars), (5, 9))
        self.assertEqual((s.big_results, s.big_result_chars, s.instruction_reads), (1, BIG_RESULT_SIZE, 1))
        self.assertAlmostEqual(s.cost, 13 + 1.25 * 1000 + 0.1 * 2030 + 5 * 100)
        self.assertEqual(s.tools, {"Bash": 2, "Read": 1})

    def test_reviewer_and_main_session(self):
        reviewer = self.summaries["design-reviewer"]
        self.assertEqual((reviewer.turns, reviewer.fresh_in, reviewer.out), (1, 105, 10))
        self.assertAlmostEqual(reviewer.cost, 5 + 125 + 50)
        main = self.summaries["(main)"]
        self.assertEqual((main.turns, main.brief_chars, main.relay_chars), (2, 0, 0))
        self.assertAlmostEqual(main.cost, 4 + 1.25 * 500 + 0.1 * 500 + 5 * 30)
        self.assertEqual(main.tools, {"Agent": 1})

    def test_two_sessions_add_up(self):
        second = build_session(Path(self.tmp.name) / "again")
        both = {s.role: s for s in measure.summarize(
            measure.measure_session(self.session) + measure.measure_session(second))}
        self.assertEqual((both["implementer"].instances, both["implementer"].turns), (2, 6))

    def test_command_line_outputs(self):
        for flags, expected in ((["--tool-tally"], "implementer: Bash 2, Read 1"), (["--json"], '"role": "implementer"')):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(measure.main([str(self.session), *flags]), 0)
            self.assertIn(expected, out.getvalue())


if __name__ == "__main__":
    unittest.main()
