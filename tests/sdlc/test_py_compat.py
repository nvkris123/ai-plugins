"""py_compat: the TOML reader and StrEnum shim that let the scripts run on Python 3.8 and newer."""
from __future__ import annotations

import sys
import unittest

from sdlc_testlib import PLUGINS_DIR, SDLC_ROOT, load_script

compat = load_script(SDLC_ROOT / "scripts" / "py_compat.py", "py_compat_under_test")

try:
    import tomllib
except ImportError:  # Python before 3.11: there is nothing to compare against
    tomllib = None

TRICKY = r'''
# a comment
top = "a \"quoted\" \\ word \u00e9 \t tab"   # trailing comment
literal = 'C:\no\escapes'
number = 42
negative = -7
big = 1_000
ratio = 2.5
flag = true
off = false
list = ["x", 'y', "a#b"]
multi = [
  "one",   # first
  "two",
]
nested = [[1, 2], ["a"]]

[tier.strong]
name = "opus"

[ agents.code-reviewer ]
tools = ["read_file", "run_command"]
body = \'\'\'
first line
"quotes" and 'single' \ backslash # not a comment
last line\'\'\'
'''.replace("\\'\\'\\'", "'''")

VALID_TOML_DECLINED = frozenset({"array of tables", "multi-line basic string"})  # real TOML this reader refuses

BAD_TEXTS = {
    "unterminated string": 'a = "oops\n',
    "unterminated literal block": "a = \'\'\'never closed\n",
    "key set twice": "a = 1\na = 2\n",
    "table defined twice": "[t]\na = 1\n[t]\nb = 2\n",
    "array of tables": "[[t]]\na = 1\n",
    "multi-line basic string": 'a = """x"""\n',
    "junk after a value": "a = 1 b = 2\n",
    "no value": "a =\n",
    "bad escape": 'a = "\\q"\n',
}


class ReaderTest(unittest.TestCase):
    def test_reads_the_tricky_file(self):
        data = compat.loads(TRICKY)
        self.assertEqual(data["top"], 'a "quoted" \\ word \u00e9 \t tab')
        self.assertEqual(data["literal"], r"C:\no\escapes")
        self.assertEqual((data["number"], data["negative"], data["big"], data["ratio"]), (42, -7, 1000, 2.5))
        self.assertEqual((data["flag"], data["off"]), (True, False))
        self.assertEqual(data["list"], ["x", "y", "a#b"])
        self.assertEqual(data["multi"], ["one", "two"])
        self.assertEqual(data["nested"], [[1, 2], ["a"]])
        self.assertEqual(data["tier"]["strong"]["name"], "opus")
        self.assertEqual(data["agents"]["code-reviewer"]["tools"], ["read_file", "run_command"])
        self.assertEqual(data["agents"]["code-reviewer"]["body"],
                         "first line\n\"quotes\" and 'single' \\ backslash # not a comment\nlast line")

    def test_bad_toml_raises_the_toml_error_with_a_line_number(self):
        for label, text in BAD_TEXTS.items():
            with self.subTest(label), self.assertRaisesRegex(compat.TOMLDecodeError, r"line \d+"):
                compat.loads(text)

    def test_the_error_is_a_value_error(self):
        self.assertTrue(issubclass(compat.TOMLDecodeError, ValueError))

    def test_crlf_text_reads_like_lf(self):
        self.assertEqual(compat.loads("a = 1\r\nb = '''x\r\ny'''\r\n"), {"a": 1, "b": "x\ny"})

    def test_empty_text_is_an_empty_table(self):
        self.assertEqual(compat.loads("  \n# only a comment\n"), {})


@unittest.skipIf(tomllib is None, "tomllib needs Python 3.11 or newer")
class MatchesTomllibTest(unittest.TestCase):
    def test_every_toml_file_in_the_repo_reads_the_same(self):
        files = sorted(p for p in PLUGINS_DIR.rglob("*.toml") if "__pycache__" not in p.parts)
        self.assertGreaterEqual(len(files), 9)  # the config, five Codex roles and three CXO roles
        for path in files:
            with self.subTest(path.relative_to(PLUGINS_DIR).as_posix()):
                self.assertEqual(compat.loads(path.read_text()), tomllib.loads(path.read_text()))

    def test_the_tricky_file_reads_the_same(self):
        self.assertEqual(compat.loads(TRICKY), tomllib.loads(TRICKY))

    def test_bad_texts_are_bad_for_tomllib_too(self):
        for label, text in BAD_TEXTS.items():
            if label in VALID_TOML_DECLINED:
                continue
            with self.subTest(label), self.assertRaises(tomllib.TOMLDecodeError):
                tomllib.loads(text)


class StrEnumShimTest(unittest.TestCase):
    class Mode(compat.ShimStrEnum):
        READ = "read-only"
        WRITE = "workspace-write"

    def test_str_format_and_value_are_the_value(self):
        mode = self.Mode.READ
        self.assertEqual((str(mode), f"{mode}", f"{mode:>12}", mode.value), ("read-only", "read-only", "   read-only", "read-only"))

    def test_compares_and_looks_up_like_a_string(self):
        self.assertEqual(self.Mode("workspace-write"), self.Mode.WRITE)
        self.assertEqual(self.Mode.READ, "read-only")
        self.assertIn(self.Mode.READ, {"read-only"})

    def test_the_module_exports_a_working_strenum_and_tomllib(self):
        self.assertTrue(issubclass(compat.StrEnum, str))
        self.assertEqual(compat.tomllib.loads("a = 1"), {"a": 1})
        self.assertTrue(hasattr(compat.tomllib, "TOMLDecodeError"))
        self.assertEqual(sys.version_info >= (3, 11), compat.tomllib is tomllib)


if __name__ == "__main__":
    unittest.main()
