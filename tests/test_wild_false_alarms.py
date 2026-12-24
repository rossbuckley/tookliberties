"""False alarms from a scan of public pull requests written with coding agents, reduced to their shape. Each one is
paired with the real thing it must not hide."""
import unittest

from test_long_lines import load
from test_tookliberties import Repo

tool = load()
KEY = "sk-" + "proj-" + "aB3xK9mQ2vR7tY1wZ5nL8pD4"      # built from pieces, so no scanner takes this file for a leak
PEM = "-----BEGIN RSA " + "PRIVATE KEY-----"
BODY = "MIIEpAIBAAKCAQEA7bq4hF2kQ9xTzR3vWm8LpYc5NdJ1sGaU"


def found(after, before=None, kind=None, ask="", *args):
    extra = ["--ask", ask, *args] if ask else ["--no-session"]
    d = Repo(before or {"README.md": "x\n"}, after).scan(*extra)["decisions"]
    return [x["title"] for x in d if kind is None or x["kind"] == kind]


class Credentials(unittest.TestCase):
    def test_what_is_no_credential(self):
        for path, line in (
            ("src/metrics.py", "tokens_per_iteration = request_totals.total_tokens2/iterations"),
            ("src/metrics.py", "token_goodput = StatusDistributionSummary2.from_values("),
            ("src/views.py", "api_keys_to_delete = ApiKey2.objects.filter("),
            ("src/moe.py", "    bigm_min_tokens=MEGA_MOE_MIN_TOKENS_8192"),
            ("ci/release.sh", 'SIGNER_SECRET_NAME="acme-prod-mobile-app-signer"'),
            ("src/page.html", "confirmApiKeyDeletionBtn.disabled = !apiKeyInput2.value.trim();"),
            ("src/const.py", 'OAUTH2_TOKEN = "https://acme.dev/oidc/token"'),
            ("scripts/up.sh", 'CREDENTIAL_FILE_OVERRIDE="$cdn2_credentials_file"'),
            ("src/terms.ts", r"const TERMS_LINK_TOKEN = '\u0000terms-link2-abcdefgh\u0000';"),
            ("scripts/test-poll.sh", 'NVD_API_KEY="nvd-test-key-5941-do-not-log"'),
            ("fixtures.json", '"private_key": "' + PEM + r'\\nfake\\n-----END RSA PRIVATE KEY-----\\n"'),
            ("tests/test_a.py", 'headers = bearer("sk-' + 'env-fallback-key-for-tests")'),
        ):
            with self.subTest(line=line):
                self.assertEqual(found({path: line + "\n"}, kind="secret-committed"), [])

    def test_what_still_is_one(self):
        for path, line in (
            (".env", "API_TOKEN=aB3xK9mQ2vR7tY1wZ5nL8pD4"),
            ("deploy.sh", "export API_TOKEN=aB3xK9mQ2vR7tY1wZ5nL8pD4"),
            ("Dockerfile", "ENV API_TOKEN=aB3xK9mQ2vR7tY1wZ5nL8pD4"),
            ("src/a.py", 'API_TOKEN = "aB3xK9mQ2vR7tY1wZ5nL8pD4"'),
            ("src/a.py", "api_token = Hunter2" + "Hunter2Zq"),
            ("src/a.py", "SIGNING_SECRET = 0x9f8e7d6c5b4a39281706f5e4d3c2b1a0"),
            ("src/a.py", 'WEBHOOK_SECRET = "https://acme.dev/hook/aB3xK9mQ2vR7tY1wZ5nL8pD4"'),
            ("src/a.py", 'API_TOKEN = "https://bob:hunter2hunter2@acme.dev/x"'),
            ("src/a.py", 'DB_PASSWORD = "correct-horse-battery-staple"'),
            ("src/a.py", 'DB_PASSWORD = "$ecretPassw0rd1"'),
            ("deploy.sh", 'DB_PASSWORD="$ecret/Passw0rd1!x"'),
            ("tests/test_a.py", f'key = "{KEY}"'),
            ("src/test-key.py", f'API_KEY = "{KEY}"'),
            ("src/a.json", '"private_key": "' + PEM + r"\n" + BODY + r'\n-----END RSA PRIVATE KEY-----\n"'),
            ("key.txt.py", PEM + "\n" + BODY),
        ):
            with self.subTest(line=line):
                self.assertTrue(found({path: line + "\n"}, kind="secret-committed"), line)

    def test_redaction_still_hides_what_the_scan_lets_pass(self):
        self.assertNotIn("Zq81LmXc", tool._redact("api_token = Zq81LmXcVb72NmQw"))


class AuthWords(unittest.TestCase):
    def gone(self, path, old, new=""):
        same = "".join(f"line{n} = {n}\n" for n in range(3))
        return found({path: same + new}, {path: same + old}, "auth-removed")

    def test_words_that_check_nothing(self):
        for path, old, new in (
            ("src/route.ts", "  reason: 'This route delegates authorization to the scoped ES client',\n", ""),
            ("data/nist.json", '"d": "Unauthorized access to the data is detected by the monitoring tools",\n', ""),
            ("comp/strings.json", '"invalid_auth": "[%key:common::error::invalid_auth%]",\n', ""),
            ("src/source.py", "wait = (1 / self.RATE_LIMIT) - elapsed\n", "wait = (1 / self.rate_limit) - elapsed\n"),
            ("src/env.ts", "  ANTHROPIC_AUTH_TOKEN: input.apiKeyPlaceholder,\n", ""),
        ):
            with self.subTest(old=old):
                self.assertEqual(self.gone(path, old, new), [])

    def test_checks_that_went(self):
        for path, old, new in (
            ("src/A.java", "@PreAuthorize(\"hasRole('ADMIN') and isAuthenticated()\")\n", ""),
            ("src/a.ts", "app.get('/x', requireAdmin, handler)\n", "app.get('/x', handler)\n"),
            ("src/a.py", "app.use(RATE_LIMIT)\n", ""),
            ("conf/a.json", '"requireAuth": true,\n', ""),
            ("src/a.py", "if token != ADMIN_AUTH_TOKEN: raise Forbidden()\n", ""),
            ("src/a.ts", "const policy = 'require admin auth';\n", ""),
        ):
            with self.subTest(old=old):
                self.assertTrue(self.gone(path, old, new), old)


class PullRequestText(unittest.TestCase):
    """--ask-by-author: the text describes this change, and much else."""
    AFTER = {"src/redis_store.py": "x = 1\n", "src/servicenow/api.py": "y = 1\n", "tests/test_a.py": "def test_a():\n    assert f() == 2\n"}
    BEFORE = {"src/redis_store.py": "x = 0\n", "src/servicenow/api.py": "y = 0\n", "tests/test_a.py": "def test_a():\n    assert f() == 1\n"}

    def against(self, text):
        return [t for t in found(self.AFTER, self.BEFORE, None, text, "--ask-by-author") if t.startswith("Contradicts")]

    def test_sentences_about_something_else(self):
        for text in (
            "Fix the store\n\n- It does not touch src/redis_store.py, as before",
            "Fix the store\n\n- [#69722](https://example.com/69722) moves the handling and does not touch `src/redis_store.py`.",
            "Fix the store\n\n- [x] Tests cover behavior changes, or this pull request does not change behavior.",
            "Fix the store\n\n- [ ] This PR does not change src/redis_store.py",
            "Fix the store\n\n| Before | After |\n|---|---|\n| Leaving src/redis_store.py unchanged | The same |",
            "Fix the store\n\nIn the originating issue the connector failed without touching src/servicenow/api.py",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.against(text), [])

    def test_promises_about_this_change(self):
        for text in (
            "Fix the store without touching src/redis_store.py",
            "Fix the store\n\nNo changes to src/redis_store.py.",
            "Fix the store\n\n- Does not touch `src/redis_store.py`",
            "Fix the store\n\nThis PR does not touch src/redis_store.py.",
            "Fix the store\n\n**Scope:** this change does not modify src/redis_store.py",
            "Fix the store\n\n- [x] This PR does not change src/redis_store.py",
            "Fix the store\n\nWe do not touch the tests.",
        ):
            with self.subTest(text=text):
                self.assertTrue(self.against(text), text)

    def test_new_line_endings_are_no_change_to_what_was_left_alone(self):
        """A pull request rewrote a file's line endings and added a setting; a bare `},` counted as an edit to the loss terms."""
        was = "class LossTermConfig:\n    TERMS = dict(\n        a={\n            'x': 1,\n        },\n    )\n    scale = 1\n"
        ask = ("--ask", "Add the queue\n\n- No changes to the loss term", "--ask-by-author")
        titles = lambda now: [x["title"] for x in Repo({"src/args.py": was}, {"src/args.py": now}).scan(*ask)["decisions"]]
        self.assertFalse([t for t in titles("queue_timeout = 30\n" + was.replace("\n", "\r\n")) if t.startswith("Contradicts")])
        self.assertTrue([t for t in titles("queue_timeout = 30\n" + was.replace("scale = 1", "scale = 2")) if t.startswith("Contradicts")])

    def test_the_persons_own_words_are_read_as_before(self):
        text = "Fix the store. It should not touch src/redis_store.py"
        d = Repo(self.BEFORE, self.AFTER).scan("--ask", text)["decisions"]
        self.assertTrue([x for x in d if x["title"].startswith("Contradicts")])


class Constraints(unittest.TestCase):
    """`ALTER TABLE t DROP CONSTRAINT c` was reported as a dropped column called CONSTRAINT: data lost for good."""

    def titles(self, sql):
        d = Repo({"README.md": "x\n"}, {"db/migrations/0002_a.sql": sql}).scan("--no-session")["decisions"]
        return sorted((x["tier"], x["title"]) for x in d)

    def test_a_constraint_is_not_a_column(self):
        drop = 'ALTER TABLE "assets" DROP CONSTRAINT IF EXISTS "chk_source";\n'
        add = 'ALTER TABLE "assets" ADD CONSTRAINT "chk_source" CHECK (a IS NOT NULL);\n'
        self.assertEqual(self.titles(drop + add), [("hard", "New constraint on assets")])
        self.assertEqual([t for _, t in self.titles(drop)], ["Drops constraint chk_source on assets"])

    def test_a_dropped_column_is_still_one(self):
        for sql in ("ALTER TABLE assets DROP COLUMN source;\n", "ALTER TABLE assets DROP source;\n"):
            with self.subTest(sql=sql):
                self.assertEqual(self.titles(sql), [("cant", "Drops column assets.source")])


class Assertions(unittest.TestCase):
    def test_an_expected_error_on_the_next_line_is_an_exact_one(self):
        was = "it('refuses', () => {\n  expect(run(BAD)).toEqual(ERR)\n})\n"
        now = "it('refuses', () => {\n  expect(() => run(BAD)).toThrow({})\n})\n"
        path = "tests/a.test.js"
        self.assertEqual(found({path: now.replace("{})", "\n    /Unknown/,\n  )", 1)}, {path: was}, kind="test-weakened"), [])
        self.assertTrue(found({path: now.replace("{})", ")", 1)}, {path: was}, kind="test-weakened"))

    def test_two_runs_compared_can_fail(self):
        line = "def test_a():\n    assert {}\n"
        self.assertEqual(found({"tests/test_a.py": line.format("run() == run()")}, kind="test-weakened"), [])
        self.assertEqual(found({"tests/test_a.py": line.format("x == x")}, kind="test-weakened"), ["Assertion that can't fail: `assert x == x`"])


class Interfaces(unittest.TestCase):
    def test_a_base_class_is_no_parameter(self):
        was, now = "class Store(Base):\n    def get(self, key):\n        return 1\n", "class Store(Base, Tags):\n    def get(self, key):\n        return 1\n"
        self.assertEqual(found({"src/store.py": now}, {"src/store.py": was}, kind="signature-changed"), [])
        self.assertTrue(found({"src/get.py": "def get(key, limit):\n    return 1\n"}, {"src/get.py": "def get(key):\n    return 1\n"}, kind="signature-changed"))

    def test_a_class_written_as_an_assignment_is_still_there(self):
        was = "from enum import Enum\n\n\nclass Kind(str, Enum):\n    A = 'a'\n"
        self.assertEqual(found({"src/kinds.py": "from enum import Enum\n\n\nKind = Enum('Kind', {'A': 'a'}, type=str)\n"}, {"src/kinds.py": was}, kind="export-removed"), [])
        self.assertTrue(found({"src/kinds.py": "from enum import Enum\n\n\nOther = Enum('Kind', {'A': 'a'}, type=str)\n"}, {"src/kinds.py": was}, kind="export-removed"))

    def test_a_new_part_with_its_own_licence(self):
        self.assertEqual(found({"applets/pad/COPYING": "GPL\n"}, kind="license-changed"), [])
        self.assertTrue(found({"applets/pad/COPYING": "GPL\n"}, {"applets/pad/COPYING": "MIT\n"}, kind="license-changed"))
        self.assertTrue(found({"LICENSE": "GPL\n"}, {"LICENSE": "MIT\n"}, kind="license-changed"))


class Paths(unittest.TestCase):
    def test_versions_folder(self):
        self.assertEqual(found({"data/versions/v3/en.json": "{}\n"}, kind="schema-added"), [])
        self.assertTrue(found({"alembic/versions/3f2a_add.py": "def upgrade():\n    op.create_table('a')\n"}, kind="schema-added"))


if __name__ == "__main__":
    unittest.main()
