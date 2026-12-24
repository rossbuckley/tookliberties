"""A release edits the project's version and the tests that name it. That edit alone is easy to undo; anything else that a
test expects differently stays hard."""
import unittest

from test_tookliberties import Repo

PY = "[project]\nname = \"a\"\nversion = \"{}\"\n"
TEST = "def test_v():\n    assert run('--version') == {}\n"


class VersionExpectation(unittest.TestCase):
    def tiers(self, before, after):
        d = Repo(before, after).scan()["decisions"]
        return [x["tier"] for x in d if x["kind"] == "test-expectation"]

    def pair(self, old, new, path="pyproject.toml", text=PY, bump=("0.5.0", "0.6.0"), test="tests/test_a.py", body=TEST):
        return self.tiers({path: text.format(bump[0]), test: body.format(old)}, {path: text.format(bump[1]), test: body.format(new)})

    def test_the_version_moves_and_the_test_follows(self):
        for path, text in (
            ("pyproject.toml", PY),
            ("package.json", '{{\n  "name": "a",\n  "version": "{}"\n}}\n'),
            ("Cargo.toml", '[package]\nname = "a"\nversion = "{}"\n'),
            ("VERSION", "{}\n"),
            ("src/a/__init__.py", '__version__ = "{}"\n'),
            ("a.py", 'VERSION = "{}"  # bumped by hand\n'),
            ("src/version.ts", "export const VERSION = '{}';\n"),
            ("setup.py", 'setup(\n    name="a",\n    version="{}",\n)\n'),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.pair('"0.5.0"', '"0.6.0"', path, text), ["easy"])
        self.assertEqual(self.pair('"tool 0.5.0\\n"', '"tool 0.6.0\\n"'), ["easy"])
        self.assertEqual(self.pair('"v0.5.0"', '"v0.6.0"'), ["easy"])
        self.assertEqual(self.pair("'0.5.0'", "'0.6.0'", "package.json", '{{\n  "version": "{}"\n}}\n', test="src/a.test.ts",
                                   body="it('v', () => {{\n  expect(run('--version')).toBe({});\n}});\n"), ["easy"])

    def test_everything_else_stays_hard(self):
        for old, new, kw in (
            ('"0.5.0"', '"0.7.0"', {}),                                            # not the step the project took
            ('"0.4.0"', '"0.6.0"', {}),
            ('"0.6.0"', '"0.5.0"', {}),
            ("105", "95", {}),
            ("True", "False", {}),
            ("0.5", "0.6", {"bump": ("0.5", "0.6")}),                              # a number, not a version
            ('"0.5.0 ok"', '"0.6.0 failed"', {}),
            ('("0.5.0", 105)', '("0.6.0", 95)', {}),
            ('"10.5.0"', '"10.6.0"', {}),                                          # another version that contains it
            ('"0.5.0.1"', '"0.6.0.1"', {}),
            ('"0.5.0"', '"0.6.0"', {"text": '[tool.x]\nversion = "{}"\n'}),        # not the project's
            ('"0.5.0"', '"0.6.0"', {"path": "Cargo.toml", "text": '[dependencies.serde]\nversion = "{}"\n'}),
            ('"0.5.0"', '"0.6.0"', {"path": "a.py", "text": 'API_VERSION = "{}"\n'}),
            ('"0.5.0"', '"0.6.0"', {"path": "tests/data.py", "text": 'VERSION = "{}"\n'}),
        ):
            with self.subTest(old=old, new=new, **{k: str(v) for k, v in kw.items()}):
                self.assertEqual(self.pair(old, new, **kw), ["hard"])

    def test_no_bump_no_excuse(self):
        self.assertEqual(self.tiers({"tests/test_a.py": TEST.format('"0.5.0"')}, {"tests/test_a.py": TEST.format('"0.6.0"')}), ["hard"])

    def test_the_other_expectation_in_the_same_release_stays_hard(self):
        t = TEST + "def test_total():\n    assert total(100) == {}\n"
        got = self.tiers({"VERSION": "0.5.0\n", "tests/test_a.py": t.format('"0.5.0"', 105)},
                         {"VERSION": "0.6.0\n", "tests/test_a.py": t.format('"0.6.0"', 95)})
        self.assertEqual(sorted(got), ["easy", "hard"])


if __name__ == "__main__":
    unittest.main()
