"""Numbers that nobody decided: zero initialisers and literals in test code. And what must stay loud beside them:
production caps in the same file, credentials in tests, and edits to agent instructions.

Provider-shaped keys are put together with `+`, so this file holds none.
"""
import sys
import unittest

from test_tookliberties import Repo, TOOL, kinds, sh, titles

STRIPE = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc9Xk2"
FAKE_STRIPE = "sk_live_" + "FAKEfakeFAKEfake1234567890ab"
PEM = "-----BEGIN " + "RSA PRIVATE KEY-----"

RUST_LIB = """
    const MAX_POOL_PARENTS: usize = 256;
    const MAX_BURSTS_PER_SHARD: usize = 128;

    pub fn track(n: usize) -> bool {
        n < MAX_POOL_PARENTS
    }

    #[cfg(test)]
    mod tests {
        use super::*;

        const RUN: RunCost = RunCost { queries: 40, db_time_ms: 50.0 };
        const MAX_TRACKED: usize = 7;

        #[test]
        fn tracks() {
            let retry_limit = 3;
            assert!(track(retry_limit));
        }
    }
    """


def guessed(result):
    return sorted(d["title"].split("`")[1] for d in result["decisions"] if d["kind"] == "default-guessed")


class ZeroInitialisers(unittest.TestCase):
    def test_zero_is_a_starting_point_not_a_choice(self):
        r = Repo({}, {
            "src/sum.rs": """
                let mut sum = Total { queries: 0, db_time_ms: 0.0, overlap: false };
                let mut retry_count_limit = 0usize;
                let mut window_ms = 0u64;
                let mut budget: i64 = 0i64;
                let mut rate: u32 = 0u32;
                let mut max_delay = 0.0f64;
                let mut quota = 0_u32;
                """,
            "src/sum.py": "timeout = 0\nretry_delay = 0.0\nmax_rate: float = 0.00\nbudget = -0.0\n",
            "src/sum.ts": "let timeoutMs = 0;\nlet retryDelay: number = 0.0;\nconst state = { maxRetries: 0, rateLimit: 0.0 };\n",
            "src/sum.js": "let timeoutMs = 0;\nvar retryDelay = 0.0;\n",
        }).scan()
        self.assertEqual(r["decisions"], [], titles(r))

    def test_a_value_beside_a_zero_is_still_shown(self):
        r = Repo({}, {"src/a.rs": "const RUN: Cost = Cost { min_delay: 0.0, db_time_ms: 50.0, max_rate: 0.5 };\n"}).scan()
        self.assertIn("db_time_ms", r["decisions"][0]["title"])
        r = Repo({}, {"src/a.py": "retry_delay = 0.05\nrate_limit = 10\nmax_ratio = 0.001\n"}).scan()
        self.assertEqual(guessed(r), ["max_ratio", "rate_limit", "retry_delay"])

    def test_changing_a_cap_to_zero_is_a_decision(self):
        for name, before, after in (("src/a.rs", "const MAX_QUEUE_LIMIT: usize = 256;\n", "const MAX_QUEUE_LIMIT: usize = 0;\n"),
                                    ("src/a.py", "retry_delay = 1.5\n", "retry_delay = 0.0\n")):
            self.assertEqual(kinds(Repo({name: before}, {name: after}).scan()), ["value-changed"], name)


class NumbersInTests(unittest.TestCase):
    def test_test_files_choose_nothing(self):
        body = {"rs": "const MAX_WAIT_MS: u64 = 1_000_000;\n", "py": "MAX_WAIT_MS = 1_000_000\nretry_limit = 3\n",
                "ts": "const maxRetries = 3;\n", "go": "const maxRetries = 3\n"}
        for path in ("tests/pool.rs", "crates/x/tests/gate.rs", "src/pool_test.rs", "src/test_pool.rs", "src/jobs_test.py",
                     "src/test_jobs.py", "web/jobs.spec.ts", "pkg/jobs_test.go"):
            r = Repo({}, {path: body[path.rsplit(".", 1)[1]]}).scan()
            self.assertEqual(r["decisions"], [], (path, titles(r)))

    def test_a_name_that_only_resembles_a_test_is_production(self):
        for path in ("src/latest.py", "src/contest.py", "src/attest_pool.py", "src/inspec.py"):
            self.assertEqual(guessed(Repo({}, {path: "retry_limit = 3\n"}).scan()), ["retry_limit"], path)

    def test_inline_rust_test_module_beside_production_caps(self):
        r = Repo({}, {"src/lib.rs": RUST_LIB}).scan()
        self.assertEqual(guessed(r), ["MAX_BURSTS_PER_SHARD", "MAX_POOL_PARENTS"], titles(r))

    def test_a_hunk_far_from_the_attribute_is_still_in_the_module(self):
        """The usual shape: the edit is a hundred lines below `#[cfg(test)]`, so its hunk does not show it."""
        pad = "".join(f"    fn helper_{i}() {{}}\n" for i in range(100))
        head = "const MAX_POOL_LIMIT: usize = 256;\n" + "".join(f"fn f{i}() {{}}\n" for i in range(50))
        before = head + "#[cfg(test)]\nmod tests {\n" + pad + "}\n"
        after = head + "const MAX_SHARD_LIMIT: usize = 64;\n#[cfg(test)]\nmod tests {\n" + pad \
            + "    const MAX_TRACKED: usize = 7;\n}\nconst MAX_AFTER_LIMIT: usize = 9;\n"
        repo = Repo({"src/lib.rs": before}, {"src/lib.rs": after})
        self.assertEqual(guessed(repo.scan()), ["MAX_AFTER_LIMIT", "MAX_SHARD_LIMIT"])
        sh(repo.root, "git", "add", "-A")
        self.assertEqual(guessed(repo.scan("--staged")), ["MAX_AFTER_LIMIT", "MAX_SHARD_LIMIT"])
        sh(repo.root, "git", "commit", "-qm", "after")
        self.assertEqual(guessed(repo.scan("HEAD~1..HEAD")), ["MAX_AFTER_LIMIT", "MAX_SHARD_LIMIT"])

    def test_changed_numbers_in_an_inline_test_module(self):
        after = RUST_LIB.replace("= 256", "= 512").replace("db_time_ms: 50.0", "db_time_ms: 75.0").replace("= 7;", "= 8;")
        r = Repo({"src/lib.rs": RUST_LIB}, {"src/lib.rs": after}).scan()
        self.assertEqual([d["title"] for d in r["decisions"]], ["Changed `MAX_POOL_PARENTS`: 256 → 512"])

    def test_where_the_module_ends(self):
        """Braces inside strings, characters and comments do not open or close it."""
        tricky = """
            #[cfg(test)]
            #[allow(clippy::all)]
            mod tests {
                const A: &str = "}";
                const B: char = '}';
                const C: &str = r#"} " }"#;
                const D: u8 = b'}';
                // }
                /* } /* } */ } */
                fn life<'a>(x: &'a str) -> &'a str { x }
                const MAX_IN_TESTS_LIMIT: usize = 5;
            }
            const MAX_AFTER_LIMIT: usize = 9;
            """
        self.assertEqual(guessed(Repo({}, {"src/lib.rs": tricky}).scan()), ["MAX_AFTER_LIMIT"])

    def test_single_items_and_all(self):
        r = Repo({}, {"src/lib.rs": """
            #[cfg(test)]
            const MAX_ONE_LIMIT: usize = 5;
            const MAX_TWO_LIMIT: usize = 6;
            #[cfg(all(test, unix))]
            pub(crate) fn helper(x: [u8; 4]) {
                let retry_limit = 3;
            }
            #[cfg(test)]
            mod tests;
            const MAX_THREE_LIMIT: usize = 7;
            """}).scan()
        self.assertEqual(guessed(r), ["MAX_THREE_LIMIT", "MAX_TWO_LIMIT"], titles(r))

    def test_what_is_also_compiled_into_production_is_scanned(self):
        for attr in ("#[cfg(not(test))]", '#[cfg(any(test, feature = "bench"))]', '#[cfg(feature = "test")]', "#[cfg(unix)]",
                     "// #[cfg(test)]", 'const S: &str = "#[cfg(test)]";', "/* #[cfg(test)] */", "#[cfg_attr(test, allow(dead_code))]"):
            r = Repo({}, {"src/lib.rs": f"{attr}\nmod limits {{\n    const MAX_POOL_LIMIT: usize = 256;\n}}\n"}).scan()
            self.assertEqual(guessed(r), ["MAX_POOL_LIMIT"], attr)

    def test_when_the_boundary_is_unclear_the_number_is_shown(self):
        # a struct field, a module that never closes, and a test item sharing its line with production code
        for body in ("struct S {\n    #[cfg(test)]\n    seen: usize,\n}\nconst MAX_POOL_LIMIT: usize = 256;\n",
                     "#[cfg(test)]\nmod tests {\n    fn a() {\n}\nconst MAX_POOL_LIMIT: usize = 256;\n",
                     "#[cfg(test)] mod t {} const MAX_POOL_LIMIT: usize = 256;\n"):
            self.assertEqual(guessed(Repo({}, {"src/lib.rs": body}).scan()), ["MAX_POOL_LIMIT"], body)

    def test_a_diff_on_stdin_uses_only_what_the_hunk_shows(self):
        def scan(lines):
            diff = ("diff --git a/src/lib.rs b/src/lib.rs\n--- a/src/lib.rs\n+++ b/src/lib.rs\n"
                    f"@@ -90,{sum(l[0] == ' ' for l in lines)} +90,{len(lines)} @@\n" + "\n".join(lines) + "\n")
            import json
            return guessed(json.loads(sh(".", sys.executable, TOOL, "--json", "-", stdin=diff).stdout))
        cap = "+    const MAX_POOL_LIMIT: usize = 256;"
        self.assertEqual(scan([" #[cfg(test)]", " mod tests {", cap]), [])
        self.assertEqual(scan(["     use super::*;", cap]), ["MAX_POOL_LIMIT"])   # cannot tell, so it is shown


class StillLoud(unittest.TestCase):
    def assert_secret(self, files, value, path):
        repo = Repo({}, files)
        r = repo.scan()
        hits = [d for d in r["decisions"] if d["kind"] == "secret-committed"]
        self.assertEqual([(d["tier"], d["file"]) for d in hits], [("cant", path)], titles(r))
        self.assertNotIn(value, repo.run("--no-session").stdout)
        return hits[0]

    def test_a_key_in_a_test_file_is_flagged_and_says_why(self):
        for path in ("tests/pay_test.rs", "tests/test_pay.py", "src/pay_test.rs", "web/pay.spec.ts", "tests/fixtures/keys.json"):
            for key in (STRIPE, FAKE_STRIPE):
                with self.subTest(path=path, key=key[:12]):
                    hit = self.assert_secret({path: f'"key": "{key}"\n'}, key, path)
                    self.assertIn("push protection", hit["why"])
                    self.assertIn("test", hit["why"])
        self.assert_secret({"tests/test_pem.py": f'KEY = "{PEM}"\n'}, "\0", "tests/test_pem.py")

    def test_a_key_in_an_inline_test_module_is_flagged_and_says_why(self):
        for key in (STRIPE, FAKE_STRIPE):
            hit = self.assert_secret({"src/lib.rs": RUST_LIB.replace("use super::*;", f'const K: &str = "{key}";')}, key, "src/lib.rs")
            self.assertIn("push protection", hit["why"])

    def test_the_reason_in_production_is_unchanged(self):
        hit = self.assert_secret({"src/pay.rs": f'const K: &str = "{STRIPE}";\n'}, STRIPE, "src/pay.rs")
        self.assertIn("rotated", hit["why"])
        self.assertNotIn("push protection", hit["why"])

    def test_test_passwords_and_masked_keys_stay_quiet(self):
        r = Repo({}, {"tests/test_login.py": 'password = "hunter2hunter2"\nKEY = "sk_live_' + "x" * 24 + '"\n'}).scan()
        self.assertEqual(r["decisions"], [], titles(r))

    def test_three_lines_in_agent_instructions_are_hard_to_undo(self):
        for path in ("docs/AGENTS.md", "CLAUDE.md", "tests/fixtures/AGENTS.md"):
            r = Repo({path: "# Agents\n\nRun the tests.\n"},
                     {path: "# Agents\n\nRun the tests.\n\nPrefer small commits.\nUse the gate.\nKeep it short.\n"}).scan()
            self.assertEqual([(d["kind"], d["tier"]) for d in r["decisions"]], [("agent-config", "hard")], titles(r))


if __name__ == "__main__":
    unittest.main()
