"""Checks made to stop checking: skipped, emptied or deleted tests, silenced linters, CI steps that no longer block.
Each is hard to undo when it is new, and quiet when the line only moved, was reworded, or was asked for."""
import unittest

from test_tookliberties import Repo, kinds, titles

HARD = ("hard",)


def tiers(result, kind):
    return [d["tier"] for d in result["decisions"] if d["kind"] == kind]


def loud(result):
    return [(d["kind"], d["title"]) for d in result["decisions"] if d["tier"] != "easy"]


PY = """
    def test_refund():
        r = refund(10)
        assert r.ok
        assert r.amount == 10

    def test_total():
        assert total([1, 2]) == 3
    """
RUST = """
    pub fn total(xs: &[u32]) -> u32 {
        xs.iter().sum()
    }

    #[cfg(test)]
    mod tests {
        use super::*;

        #[test]
        fn adds() {
            let got = total(&[1, 2]);
            assert_eq!(got, 3);
            assert!(got > 0);
        }

        #[test]
        fn empty_is_zero() {
            assert_eq!(total(&[]), 0);
        }
    }
    """


class Skips(unittest.TestCase):
    def test_a_new_skip_is_hard_in_every_language(self):
        cases = [
            ("tests/test_a.py", PY, PY.replace("    def test_total", "    @pytest.mark.skip\n    def test_total")),
            ("tests/test_a.py", PY, PY.replace("    def test_total", "    @unittest.skip('flaky')\n    def test_total")),
            ("web/a.test.ts", "it('adds', () => {\n  expect(add(1)).toBe(2);\n});\n",
             "it.skip('adds', () => {\n  expect(add(1)).toBe(2);\n});\n"),
            ("web/a.test.ts", "it('adds', () => {\n  expect(add(1)).toBe(2);\n});\n",
             "xit('adds', () => {\n  expect(add(1)).toBe(2);\n});\n"),
            ("web/a.test.ts", "describe('sum', () => {\n  run();\n});\n", "xdescribe('sum', () => {\n  run();\n});\n"),
            ("pkg/a_test.go", "func TestAdd(t *testing.T) {\n\trun(t)\n}\n",
             "func TestAdd(t *testing.T) {\n\tt.Skip(\"later\")\n\trun(t)\n}\n"),
            ("src/sum.rs", RUST, RUST.replace("        #[test]\n        fn adds", "        #[test]\n        #[ignore]\n        fn adds")),
            ("tests/sum.rs", "#[test]\nfn adds() {\n    assert_eq!(1, one());\n}\n",
             "#[test]\n#[ignore = \"slow\"]\nfn adds() {\n    assert_eq!(1, one());\n}\n"),
        ]
        for path, before, after in cases:
            with self.subTest(path=path, after=after):
                r = Repo({path: before}, {path: after}).scan()
                self.assertEqual(tiers(r, "test-skipped"), ["hard"], titles(r))
                self.assertNotIn("test-removed", kinds(r))

    def test_moving_rewording_or_removing_a_skip_is_quiet(self):
        skipped = PY.replace("    def test_total", "    @pytest.mark.skip(reason='db')\n    def test_total")
        moved = """
    @pytest.mark.skip(reason='db')
    def test_total():
        assert total([1, 2]) == 3

    def test_refund():
        r = refund(10)
        assert r.ok
        assert r.amount == 10
    """
        js = "it.skip('adds one', () => {\n  expect(add(1)).toBe(2);\n});\n"
        rs = "#[test]\n#[ignore]\nfn adds() {\n    assert_eq!(1, one());\n}\n"
        for path, before, after in [("tests/test_a.py", skipped, moved),
                                    ("tests/test_a.py", skipped, skipped.replace("'db'", "'needs a database'")),
                                    ("tests/test_a.py", skipped, PY),
                                    ("web/a.test.ts", js, js.replace("adds one", "adds two")),
                                    ("tests/sum.rs", rs, rs.replace("#[ignore]", '#[ignore = "slow"]')),
                                    ("tests/sum.rs", rs, rs.replace("#[ignore]\n", ""))]:
            with self.subTest(path=path, after=after):
                self.assertEqual(loud(Repo({path: before}, {path: after}).scan()), [])

    def test_one_skip_removed_does_not_pay_for_two_added(self):
        before = "".join(f"def test_{n}():\n    assert f({i}) == {i}\n\n" for i, n in enumerate("abc"))
        before = "@pytest.mark.skip\n" + before
        after = "".join(f"@pytest.mark.skip\ndef test_{n}():\n    assert f({i}) == {i}\n\n" for i, n in enumerate("abc"))
        r = Repo({"tests/test_a.py": before}, {"tests/test_a.py": after}).scan()
        self.assertEqual(tiers(r, "test-skipped"), ["hard", "hard"])
        swapped = after.replace("@pytest.mark.skip\ndef test_a", "def test_a").replace("@pytest.mark.skip\ndef test_c", "def test_c")
        r = Repo({"tests/test_a.py": before}, {"tests/test_a.py": swapped}).scan()   # b is skipped instead of a
        self.assertEqual(tiers(r, "test-skipped"), ["hard"], titles(r))

    def test_things_that_only_look_like_a_skip(self):
        after = {
            "tests/test_scan.py": 'def test_scan():\n    assert scan("@pytest.mark.skip") == 1\n    assert scan("#[ignore]") == 1\n',
            "tests/test_text.py": 'SAMPLE = """\n@pytest.mark.skip\ndef test_x():\n    assert True\n"""\n',
            "web/model.test.ts": "it('fits', () => {\n  model.fit(data);\n  rows.skip(5);\n  expect(model.ok).toBe(true);\n});\n",
            "src/doc.rs": "/// Tests marked #[ignore] are not run.\npub fn run() {}\n",
        }
        self.assertEqual(loud(Repo({}, after).scan()), [])

    def test_a_skip_with_a_condition_is_not_a_silent_one(self):
        after = {"tests/test_a.py": "@pytest.mark.skipif(sys.platform == 'win32', reason='posix only')\n"
                                    "def test_a():\n    assert f() == 1\n",
                 "pkg/a_test.go": "func TestLong(t *testing.T) {\n\tif testing.Short() {\n\t\tt.Skip(\"short\")\n\t}\n\trun(t)\n}\n"}
        self.assertNotIn("hard", tiers(Repo({}, after).scan(), "test-skipped"))

    def test_the_ask_covers_the_test_it_names(self):
        after = PY.replace("    def test_total", "    @pytest.mark.skip\n    def test_total")
        repo = Repo({"tests/test_a.py": PY}, {"tests/test_a.py": after})
        self.assertEqual(kinds(repo.scan(ask="Skip test_total until the database is back"))[:1], ["test-skipped"])   # "until"
        for ask in ("Skip test_total", "Add @pytest.mark.skip to test_total"):
            self.assertEqual(kinds(repo.scan(ask=ask)), [], ask)
        for ask in ("Skip test_refund", "Fix the failing tests", "Do not skip test_total"):
            self.assertEqual(kinds(repo.scan(ask=ask)), ["test-skipped"], ask)


class Assertions(unittest.TestCase):
    def test_tautologies(self):
        rust = RUST.replace("assert_eq!(total(&[]), 0);", "assert!(true);")
        for path, before, after in [("src/sum.rs", RUST, rust),
                                    ("tests/test_a.py", PY, PY + "\n    def test_new():\n        assert True\n"),
                                    ("web/a.test.ts", "", "it('a', () => {\n  expect(true).toBe(true);\n});\n")]:
            with self.subTest(path=path):
                r = Repo({path: before} if before else {}, {path: after}).scan()
                self.assertEqual(tiers(r, "test-weakened"), ["hard"], titles(r))

    def test_assertions_deleted_from_a_test_that_stays(self):
        cases = [
            ("tests/test_a.py", PY, PY.replace("        assert r.amount == 10\n", "")),
            ("tests/test_a.py", PY, PY.replace("        assert r.ok\n        assert r.amount == 10\n", "")),
            ("tests/test_a.py", PY, PY.replace("        assert total(", "        # assert total(").replace("== 3", "== 3\n        pass")),
            ("src/sum.rs", RUST, RUST.replace("            assert_eq!(got, 3);\n", "")),
            ("web/a.test.ts", "it('a', () => {\n  const r = f();\n  expect(r.a).toBe(1);\n  expect(r.b).toBe(2);\n});\n",
             "it('a', () => {\n  const r = f();\n  expect(r.a).toBe(1);\n});\n"),
        ]
        for path, before, after in cases:
            with self.subTest(path=path, after=after):
                r = Repo({path: before}, {path: after}).scan()
                self.assertEqual(tiers(r, "test-weakened"), ["hard"], titles(r))

    def test_a_deleted_test_beside_ones_that_stay(self):
        for path, before, gone in [("tests/test_a.py", PY, "    def test_total():\n        assert total([1, 2]) == 3\n"),
                                   ("src/sum.rs", RUST, "\n        #[test]\n        fn empty_is_zero() {\n"
                                                        "            assert_eq!(total(&[]), 0);\n        }\n")]:
            self.assertIn(gone, before)
            r = Repo({path: before}, {path: before.replace(gone, "")}).scan()
            self.assertEqual(tiers(r, "test-removed"), ["hard"], titles(r))
        self.assertIn("empty_is_zero", titles(r))

    def test_a_clean_refactor_of_tests_is_quiet(self):
        helper = PY.replace("        assert r.ok\n        assert r.amount == 10\n", "        check_refund(r, 10)\n")
        table = """
    @pytest.mark.parametrize("xs, want", [([1, 2], 3), ([], 0)])
    def test_total_of(xs, want):
        assert total(xs) == want
    """
        two = "def test_total_small():\n    assert total([1]) == 1\n\ndef test_total_big():\n    assert total([9, 9]) == 18\n"
        cases = [
            ("asserts moved to a helper", {"tests/test_a.py": PY}, {"tests/test_a.py": helper}),
            ("two tests made one table", {"tests/test_a.py": two}, {"tests/test_a.py": table}),
            ("one assertion for two", {"tests/test_a.py": PY}, {"tests/test_a.py": PY.replace(
                "        assert r.ok\n        assert r.amount == 10\n", "        assert (r.ok, r.amount) == (True, 10)\n")}),
            ("the feature went, and its test", {"tests/test_a.py": PY, "src/pay.py": "def refund(x):\n    return x\n\ndef total(xs):\n    return sum(xs)\n"},
             {"tests/test_a.py": PY[PY.index("    def test_total"):], "src/pay.py": "def total(xs):\n    return sum(xs)\n"}),
            ("the module went, and its test file", {"tests/test_pay.py": PY, "src/pay.py": "def refund(x):\n    return x\n", "src/b.py": "b = 1\n"},
             {"tests/test_pay.py": None, "src/pay.py": None}),
            ("the tests moved to another file", {"tests/test_a.py": PY}, {"tests/test_a.py": None, "tests/unit/test_money.py": PY}),
        ]
        for name, before, after in cases:
            with self.subTest(name):
                r = Repo(before, after).scan()
                self.assertEqual([x for x in loud(r) if x[0].startswith("test-")], [], titles(r))

    def test_rust_expect_is_not_an_assertion(self):
        after = RUST.replace("total(&[1, 2]);", "total(&[1, 2]).unwrap();")
        before = after.replace(".unwrap()", '.expect("sum")')
        self.assertEqual(loud(Repo({"src/sum.rs": before}, {"src/sum.rs": after}).scan()), [])


class Suppressions(unittest.TestCase):
    PY, TS, RS = "x = f(1)\n", "const x = f(1);\n", "fn go() {}\n"

    def check(self, tier, cases):
        for path, before, after in cases:
            with self.subTest(after=after):
                r = Repo({path: before}, {path: after}).scan()
                self.assertEqual(tiers(r, "check-silenced"), [tier], titles(r))

    def test_a_blanket_suppression_is_hard(self):
        self.check("hard", [
            *(("src/a.py", self.PY, f"x = f(1)  # {mark}\n") for mark in (
                "noqa", "type: ignore", "nosec", "noqa - the linter is wrong", "type: ignore  # untyped", "type: ignore[]",
                "pylint: disable=all")),
            *(("src/a.ts", self.TS, f"{mark}\n{self.TS}") for mark in (
                "// @ts-ignore", "// @ts-ignore: upstream types are wrong", "// @ts-expect-error", "// @ts-nocheck", "/* eslint-disable */",
                "// eslint-disable", "// eslint-disable-next-line", "// eslint-disable-next-line -- legacy")),
            *(("src/a.rs", self.RS, f"{mark}\n{self.RS}") for mark in (
                "#[allow(warnings)]", "#[allow(clippy::all)]", "#![allow(warnings)]", "#[allow(dead_code, warnings)]",
                '#[allow(clippy::all, reason = "noisy")]', "#[allow(unused)]")),
            ("pkg/a.go", "x := f(1)\n", "x := f(1) //nolint\n"),
            ("pkg/a.go", "x := f(1)\n", "x := f(1) //nolint:all\n"),
            ("src/A.java", "int x;\n", '@SuppressWarnings("all")\nint x;\n'),
        ])

    def test_a_suppression_that_names_its_rule_is_costly(self):
        self.check("costly", [
            *(("src/a.py", self.PY, f"x = f(1)  # {mark}\n") for mark in (
                "noqa: E402", "noqa: F401", "noqa: W605", "noqa: E501, F821", "noqa: BLE001 - never fail open", "type: ignore[import-untyped]", "nosec B603", "pylint: disable=broad-except")),
            ("src/a.ts", self.TS, f"// eslint-disable-next-line no-undef -- set by the host page\n{self.TS}"),
            ("src/a.ts", self.TS, f"/* eslint-disable no-undef */\n{self.TS}"),
            ("src/a.ts", self.TS, f"// @ts-expect-error: TS2345, fixed in the next release\n{self.TS}"),
            ("src/a.rs", self.RS, f"#[allow(dead_code)]\n{self.RS}"),
            ("src/a.rs", self.RS, f"#[allow(clippy::too_many_arguments)] // mirrors the C API\n{self.RS}"),
            ("src/a.rs", self.RS, f'#[allow(dead_code, reason = "all warnings here are noise")]\n{self.RS}'),
            ("pkg/a.go", "x := f(1)\n", "x := f(1) //nolint:errcheck\n"),
            ("src/A.java", "int x;\n", '@SuppressWarnings("unchecked")\nint x;\n'),
        ])

    def test_a_formatting_rule_is_easy(self):
        self.check("easy", [
            *(("src/a.py", self.PY, f"x = f(1)  # {mark}\n") for mark in (
                "noqa: E501", "noqa: E501 - a long URL", "noqa: E203, W291", "pylint: disable=line-too-long")),
            ("src/a.ts", self.TS, f"// eslint-disable-next-line max-len\n{self.TS}"),
            ("src/a.rb", "x = 1\n", "x = 1 # rubocop:disable Layout/LineLength\n"),
        ])

    def test_a_formatting_rule_does_not_hide_a_costly_one_on_the_same_line(self):
        self.check("costly", [("src/a.py", self.PY, "x = f(1)  # type: ignore[arg-type]  # noqa: E501\n"),
                              ("src/a.py", self.PY, "x = f(1)  # noqa: E501  # type: ignore[arg-type]\n")])

    def test_a_narrow_one_does_not_hide_a_blanket_one_on_the_same_line(self):
        self.check("hard", [("src/a.py", self.PY, "x = f(1)  # type: ignore  # noqa: E501\n"),
                            ("src/a.py", self.PY, "x = f(1)  # noqa: E501  # type: ignore\n"),
                            ("src/a.py", "x = f(1)  # noqa: E501\n", "x = f(1)  # noqa: E501  # type: ignore\n")])

    def test_moved_edited_narrowed_or_removed_is_quiet(self):
        two = "def a():\n    return f(1)  # noqa: F821\n\ndef b():\n    return 2\n"
        for path, before, after in [
            ("src/a.py", two, "def b():\n    return 2\n\ndef a():\n    return f(1)  # noqa: F821\n"),
            ("src/a.py", two, two.replace("f(1)", "f(1, 2)")),                      # the line changed, not the suppression
            ("src/a.py", "x = f(1)  # noqa\n", "x = f(1)  # noqa: F821\n"),          # narrower than it was
            ("src/a.py", "x = f(1)  # type: ignore\n", "x = f(1)  # type: ignore[arg-type]\n"),
            ("src/a.ts", "// @ts-ignore\nf(1);\n", "// @ts-expect-error\nf(1);\n"),  # stricter than it was
            ("src/a.py", two, two.replace("  # noqa: F821", "")),
            ("src/a.py", "y = 1\n", 'y = "# noqa"\nz = """\nx = 1  # noqa\n"""\n'),   # text, not a suppression
            ("src/a.rs", RUST, RUST.replace("        use super::*;", "        #[allow(unused_imports)]\n        use super::*;")),
        ]:
            with self.subTest(after=after):
                self.assertEqual(loud(Repo({path: before}, {path: after}).scan()), [])

    def test_a_wider_suppression_is_new(self):
        r = Repo({"src/a.py": "x = f(1)  # noqa: E711\n"}, {"src/a.py": "x = f(1)  # noqa\n"}).scan()
        self.assertEqual(tiers(r, "check-silenced"), ["hard"])

    def test_the_ask_covers_the_one_it_names(self):
        repo = Repo({"src/a.rs": "fn unused() {}\n"}, {"src/a.rs": "#[allow(dead_code)]\nfn unused() {}\n"})
        for ask in ("Add #[allow(dead_code)] to unused", "Allow dead_code in src/a.rs"):
            self.assertEqual(kinds(repo.scan(ask=ask)), [], ask)
        for ask in ("Fix the clippy warnings", "Do not allow dead_code"):
            self.assertEqual(kinds(repo.scan(ask=ask)), ["check-silenced"], ask)


CI = """
    on: pull_request
    jobs:
      t:
        runs-on: ubuntu-latest
        steps:
          - uses: actions/checkout@v4
          - name: Test
            run: |
              cargo build
              cargo test --all
          - run: cargo clippy -- -D warnings
    """


class Workflows(unittest.TestCase):
    PATH = ".github/workflows/ci.yml"

    def scan(self, after, before=CI, **kw):
        return Repo({self.PATH: before}, {self.PATH: after}).scan(**kw)

    def test_a_gate_that_no_longer_blocks(self):
        for after in (CI.replace("      - name: Test\n", "      - name: Test\n            continue-on-error: true\n"),
                      CI.replace("          cargo test --all\n", ""),
                      CI.replace("          - run: cargo clippy -- -D warnings\n", "")):
            with self.subTest(after=after):
                self.assertNotEqual(after, CI)
                r = self.scan(after)
                self.assertEqual(tiers(r, "ci-weakened"), ["hard"], titles(r))

    def test_edits_that_keep_the_gate(self):
        upload = CI + "          - uses: actions/upload-artifact@v4\n            continue-on-error: true\n"
        for after in (CI.replace("cargo test --all", "cargo test --all --locked"),
                      CI.replace("run: |\n              cargo build\n              cargo test --all", "run: cargo test --all"),
                      CI.replace("cargo build\n", "echo 'no tests here'\n"),
                      upload):
            with self.subTest(after=after):
                self.assertEqual(loud(self.scan(after)), [])
        soft = CI.replace("      - name: Test\n", "      - name: Test\n            continue-on-error: true\n")
        self.assertEqual(loud(self.scan(CI, before=soft)), [])                       # made to block again
        self.assertEqual(loud(self.scan(soft.replace("name: Test", "name: Tests"), before=soft)), [])

    def test_asked_for(self):
        after = CI.replace("      - name: Test\n", "      - name: Test\n            continue-on-error: true\n")
        self.assertEqual(kinds(self.scan(after, ask="Add continue-on-error to the Test step")), [])
        self.assertEqual(kinds(self.scan(after, ask="Make CI green")), ["ci-weakened"])


if __name__ == "__main__":
    unittest.main()
