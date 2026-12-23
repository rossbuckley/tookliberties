"""Found by running tookliberties on its own repository: a rule is not the thing it looks for, --retro takes an ask without
stopping, and a CI assertion written another way was not removed. Each has the real case next to it, still flagged."""
import json
import unittest
from pathlib import Path

from test_retro import commit
from test_tookliberties import Repo

DANGERS = ("data-destroyed", "schema-reshaped", "tls-disabled", "access-widened", "auth-bypassed", "typecheck-loosened",
           "risky-construct", "cors-opened")


def scan(before, after):
    r = Repo(before, after).run("--json", "--all", "--no-session")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    return [(x["kind"], x["tier"], x["file"]) for x in d["decisions"]]


class PatternDefinitions(unittest.TestCase):
    def found(self, path, line):
        return [(k, t) for k, t, _ in scan({path: "\n"}, {path: "\n" + line + "\n"}) if k in DANGERS]

    def test_a_rule_is_not_the_thing_it_looks_for(self):
        for path, line in (
            ("scan.py", r'''RULES = [(_Pattern(r"""\b(?:drop_column|dropColumn)\b\W+(\w+)\W+(\w+)"""), "x")]'''),
            ("scan.py", r'''RULES = [(_Pattern(r"""\b(?:drop_table|dropTable|op\.drop_table)\b\W+(\w+)"""), "x")]'''),
            ("scan.py", r'''A = (_Pattern(r"""\b(?:rename_column|renameColumn)\b\W+(\w+)"""), "x")'''),
            ("scan.py", r'''A = (_Pattern(r"""@csrf_exempt|\bAllowAny\b"""), "x")'''),
            ("scan.py", r'''A = (_Pattern(r"""verify\s*=\s*False|VERIFY_NONE"""), "x")'''),
            ("scan.py", r'''A = (_Pattern(r"""a\+rwx|public-read|--privileged\b"""), "x")'''),
            ("scan.py", r'''CLI = _Pattern(r"^(?:chmod\b|--no-verify\b|--privileged\b)")'''),
            ("scan.py", r'''DROP_RE = r"\bdropTable\b\W+(\w+)"'''),
            ("scan.py", r'''RULE = {"pattern": r"\bdropTable\b\W+(\w+)"}'''),
            ("scan.py", r'''A = re.compile("dropTable users")'''),
            ("scan.js", r'''const drop = /\bdropTable\b\W+(\w+)/i;'''),
            ("scan.js", r'''const drop = new RegExp("dropTable users");'''),
            ("scan.go", r'''var drop = regexp.MustCompile(`dropTable users`)'''),
            ("scan.rs", r'''let drop = Regex::new(r"dropTable users").unwrap();'''),
        ):
            with self.subTest(line=line):
                self.assertEqual(self.found(path, line), [])

    def test_real_use_keeps_its_tier(self):
        for path, line, want in (
            ("db.py", 'op.drop_column("users", "email")', ("data-destroyed", "cant")),
            ("db.js", 'await knex.schema.dropTable("users");', ("data-destroyed", "cant")),
            ("db.js", 'await q.renameColumn("users", "email");', ("schema-reshaped", "hard")),
            ("views.py", "@csrf_exempt", ("auth-bypassed", "hard")),
            ("net.py", "ctx.verify_mode = ssl.VERIFY_NONE", ("tls-disabled", "hard")),
            ("up.py", 's3.put_object_acl(Bucket=b, ACL="public-read")', ("access-widened", "hard")),
            ("run.py", 'subprocess.run(["docker", "run", "--privileged", image])', ("access-widened", "hard")),
            ("run.py", 'subprocess.run(["git", "commit", "--no-verify"])', ("typecheck-loosened", "costly")),
        ):
            with self.subTest(line=line):
                self.assertEqual(self.found(path, line), [want])

    def test_looking_like_a_pattern_is_not_enough(self):
        """Real use on the same line as a rule, in a string that is run, or in one that only sounds like a rule."""
        for path, line, kind in (
            ("db.py", r'''if _Pattern(r"\bdrop_table\b").search(x): op.drop_table("users")''', "data-destroyed"),
            ("db.js", r'''if (/\bdropTable\b/.test(x)) knex.schema.dropTable("users");''', "data-destroyed"),
            ("db.py", r'''op.execute(r"SELECT dropTable users \w")''', "data-destroyed"),
            ("db.py", '''DROP_PATTERN = r"dropTable users"''', "data-destroyed"),
            ("db.py", '''DROP_PATTERN = "dropTable users"''', "data-destroyed"),
            ("db.py", r'''delete_by_pattern(r"dropTable users \w")''', "data-destroyed"),
            ("db.py", r'''run(_Pattern(r"dropTable users \w").source)''', "data-destroyed"),
            ("db.js", '''run(new RegExp("dropTable users").source)''', "data-destroyed"),
            ("db.js", '''new RegExp(`${knex.schema.dropTable("users")}`)''', "data-destroyed"),
            ("db.py", '''drop_table(re.sub("a", "b", users))''', "data-destroyed"),
            ("run.py", r'''os.system(_Pattern(r"\w").sub("", "docker run --privileged x"))''', "access-widened"),
            ("run.py", r'''sh(r"docker run --privileged \w")''', "access-widened"),
        ):
            with self.subTest(line=line):
                self.assertIn(kind, [k for k, _ in self.found(path, line)])

    def test_a_key_inside_a_pattern_object_is_still_a_key(self):
        key = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc9Xk2"
        got = scan({"a.py": "\n"}, {"a.py": f'\nK = _Pattern(r"{key}|\\bx\\b")\n'})
        self.assertIn(("secret-committed", "cant"), [(k, t) for k, t, _ in got])


NAMED = (   # a rule, a message, help text, a list of names: nothing here runs
    ('a.py', r'''RULES = [("drop", r"\b(?:drop_column|dropColumn)\b\W+(\w+)\W+(\w+)")]'''),
    ('a.py', r'''    r"\b(?:drop_table|dropTable)\b\W+(\w+)",'''),
    ('a.py', r'''    r"@csrf_exempt|\bAllowAny\b",'''),
    ('a.py', '''x = r"verify=False|[a-z]+"'''),
    ('a.py', '''x = r"(?i)verify=False"'''),
    ('a.py', '''A = re.compile(r"ALTER TABLE users DROP COLUMN email")'''),
    ('a.py', '''NAMES = ["@csrf_exempt", "AllowAny", "verify=False"]'''),
    ('a.py', '''NAMES = {"csrf_exempt": 1, "verify=False": 2}'''),
    ('a.py', '''    "InsecureSkipVerify: true",'''),
    ('a.py', '''p.add_argument("--k", help="same as verify=False in requests")'''),
    ('a.py', '''raise ValueError("verify=False is not allowed here")'''),
    ('a.py', '''log.warning("rejectUnauthorized: false turns off TLS")'''),
    ('a.py', '''"""Never pass verify=False or use @csrf_exempt."""'''),
    ('a.py', 'def f():\n    """Checks views.\n\n    Reports @csrf_exempt and verify=False.\n    """\n    return 1'),
    ('a.py', 'HELP = """\nReports verify=False and\n@csrf_exempt in views.\nAlso DROP COLUMN statements.\n"""'),
    ('a.py', '''x = 1  # verify=False would be wrong'''),
    ('a.py', '''# @csrf_exempt'''),
    ('a.py', '''print("Checks for DROP COLUMN and DROP TABLE statements")'''),
    ('a.py', '''help="flags ALTER TABLE ... DROP COLUMN in migrations"'''),
    ('a.py', '''print("We look for DROP TABLE users in your SQL")'''),
    ('a.py', '''print("finds drop_table and drop_column calls")'''),
    ('a.py', '''WORDS = ("dropTable", "drop_column", "renameColumn")'''),
    ('a.py', '''WORDS = ("dropTable", "drop_column", "rename")'''),
    ('a.py', '''msg = "shell=True is risky"'''),
    ('a.py', '''BAD = ["shell=True", "eval(", "pickle.loads("]'''),
    ('a.ts', '''const A = /drop_table|dropColumn users/i;'''),
    ('a.ts', '''const A = /@csrf_exempt|verify=False/;'''),
    ('a.ts', '''const A = [/rejectUnauthorized: false/, /AllowAny/g];'''),
    ('a.ts', r'''if (/rejectUnauthorized\s*:\s*false/.test(s)) n++;'''),
    ('a.ts', '''const A = ["rejectUnauthorized: false", "InsecureSkipVerify: true"];'''),
    ('a.ts', '''const help = `rejectUnauthorized: false is reported`;'''),
    ('a.ts', '''const x = 1; // rejectUnauthorized: false'''),
    ('a.go', '''var names = []string{"InsecureSkipVerify: true", "csrf_exempt"}'''),
    ('a.rs', '''const N: &str = "danger: verify=False";'''),
    ('a.py', '''x = s.replace("verify=False", "verify=True")'''),
    ('a.py', '''if "verify=False" in line: n += 1'''),
    ('a.py', '''if line.strip() == "@csrf_exempt": n += 1'''),
    ('migrations/1.py', '''print("Checks for DROP TABLE users in SQL")'''),
    ('migrations/1.py', 'def up():\n    """Moves rows.\n\n    Then we drop table users.\n    """'),
    ('migrations/1.py', r'''x = re.compile(r"\bDROP\s+TABLE\s+users")'''),
    ('migrations/1.py', '''RULES = [("drop", r"(?i)DROP TABLE users")]'''),
    ('a.py', 'class A:\n    """Uses\n    verify=False\n    """'),
)
REAL = {   # what each line was reported as before any of this was set aside, and still is
    (('tls-disabled', 'hard'),): (
        ('a.py', '''exec("session.verify = False")'''),
        ('a.py', '''exec("verify=False")'''),
        ('a.py', '''os.system("python -c 'get(u, verify=False)'")'''),
        ('a.py', '''subprocess.run(["bash", "-c", "curl -k https://x"])'''),
        ('s.py', '''cfg = {"verify_mode": "VERIFY_NONE"}'''),
        ('s.py', '''setattr(ctx, "verify_mode", "VERIFY_NONE")'''),
        ('a.py', '''def f(a, /, verify=False, b=1/2): pass'''),
        ('a.py', '''f(a, "/", verify=False, x="/")'''),
        ('a.py', '''x = a / b; get(u, verify=False); y = c / d'''),
        ('a.py', '''get("it's", verify=False, h="don't")'''),
        ('a.py', 'get(u,\n    verify=False,\n)'),
        ('a.py', '''log.info("start %s", get(u, verify=False))'''),
        ('a.py', '''print("got " + str(get(u, verify=False)))'''),
        ('a.py', '''raise Foo("bad: %s" % get(u, verify=False))'''),
        ('a.py', '''log.info(f"start {get(u, verify=False)}")'''),
        ('a.py', '''p.add_argument("-k", help="x", default=get(u, verify=False))'''),
        ('a.py', '''x = "verify=False"; get(u, verify=False)'''),
        ('a.py', 'CODE = """\nsession.verify = False\n"""'),
        ('a.py', 'CODE = """\nr = get(u,\n  verify=False,\n)\n"""'),
        ('a.py', 'CODE = f"""\nsome words {get(u, verify=False)} more words\n"""'),
        ('a.py', 'def f():\n    """Doc."""\n    return get(u, verify=False)'),
        ('a.py', 'def f():\n    """Doc\n    more."""; get(u, verify=False)'),
        ('a.py', '''open("c.yml", "w").write("rejectUnauthorized: false")'''),
        ('a.js', '''const re = /x/; get({ rejectUnauthorized: false }); const s = /y/;'''),
        ('a.js', '''f(a, { rejectUnauthorized: false }) / 2, /x/'''),
        ('a.js', '''fetch("/a/b", { rejectUnauthorized: false, p: "/c/" })'''),
        ('a.js', '''const s = "a: /x, y"; get({ rejectUnauthorized: false }); const t = "/z";'''),
        ('a.js', '''new Function("return get({ rejectUnauthorized: false })")'''),
        ('a.js', '''run(/rejectUnauthorized: false/.source)'''),
        ('a.go', '''c := &tls.Config{ServerName: "x", InsecureSkipVerify: true, NextProtos: []string{"h2"}}'''),
        ('n.py', '''requests.get(url, verify=False)'''),
        ('n.py', '''requests.get("https://a.b", verify=False)'''),
        ('n.py', '''requests.post(f"{base}/x", json={"a": "b"}, verify=False)'''),
        ('n.py', '''x = f"{requests.get(url, verify=False).text}"'''),
        ('n.ts', '''const a = new https.Agent({ rejectUnauthorized: false });'''),
        ('n.ts', '''const a = `${get(u, { rejectUnauthorized: false })}`;'''),
        ('n.go', '''c := &tls.Config{InsecureSkipVerify: true}'''),
        ('n.py', '''os.environ["NODE_TLS_REJECT_UNAUTHORIZED"] = "0"'''),
        ('n.py', '''env = ["NODE_TLS_REJECT_UNAUTHORIZED=0"]'''),
        ('n.py', '''exec("requests.get(u, verify=False)")'''),
        ('n.py', '''os.system('python3 -c "import requests; requests.get(1, verify=False)"')'''),
        ('n.sh', '''python3 -c "import requests; requests.get(1, verify=False)"'''),
        ('c.yml', '''    rejectUnauthorized: false'''),
    ),
    (('auth-bypassed', 'hard'),): (
        ('a.py', '''subprocess.run(["server", "--auth=false"])'''),
        ('s.py', '''    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],'''),
        ('s.py', '''permission_classes = ["AllowAny"]'''),
        ('s.py', '''permission_classes = ["IsUser", "AllowAny"]'''),
        ('s.py', '''cfg = {"require_auth": False}'''),
        ('s.py', '''url = base + "?auth=false"'''),
        ('a.py', 'CODE = """\n@csrf_exempt\ndef hook(r): ...\n"""'),
        ('a.rb', '''skip_before_action :authenticate'''),
        ('a.java', '''http.csrf().disable().authorizeRequests().antMatchers("/x").permitAll();'''),
        ('a.cs', '''[AllowAnonymous]'''),
        ('v.py', '''@csrf_exempt'''),
        ('v.py', '@csrf_exempt\ndef hook(r): pass'),
        ('v.py', '''permission_classes = [AllowAny]'''),
    ),
    (('access-widened', 'hard'),): (
        ('a.py', '''subprocess.run("docker run --privileged x", shell=True)'''),
        ('a.py', '''cmd = "chmod 777 /etc"'''),
    ),
    (('risky-construct', 'costly'),): (
        ('a.py', '''cmd = "curl https://x | sh"'''),
        ('a.js', '''el.innerHTML = "<b>" + x;'''),
        ('a.js', '''const t = `<p v-html="x"></p>`;'''),
        ('a.js', '''const t = '<button onclick="eval(code)">';'''),
        ('r.py', '''subprocess.run(cmd, shell=True)'''),
    ),
    (('data-destroyed', 'cant'),): (
        ('a.js', '''schema["dropTable"]("users")'''),
        ('a.js', '''const q = `x ${ schema.dropTable("users") } y`;'''),
        ('a.js', '''console.log("dropping now"); schema.dropTable("users");'''),
        ('a.py', '''ops = [("drop_table", "users"), ("drop_column", "users", "email")]'''),
        ('a.py', '''getattr(op, "drop_table")("users")'''),
        ('a.py', '''log.info("dropping"); op.drop_table("users")'''),
        ('a.rb', '''drop_table :users'''),
        ('migrations/1.py', '''cursor.execute("ALTER TABLE u DROP COLUMN x")'''),
        ('migrations/1.py', '''cursor.execute("DROP TABLE users")'''),
        ('migrations/1.py', '''op.execute("BEGIN; DROP TABLE users")'''),
        ('migrations/1.py', 'op.execute("""\nDROP TABLE users;\n""")'),
        ('migrations/1.py', 'op.execute("""Notes here\nDROP TABLE users;\n""")'),
        ('migrations/1.js', '''await knex.raw("SELECT 1; DROP TABLE users");'''),
        ('migrations/1.js', '''await knex.raw(`DROP TABLE users`);'''),
        ('migrations/1.py', r'''op.execute(r"DROP TABLE users -- \w")'''),
        ('migrations/1.py', '''print("done"); op.execute("DROP TABLE users")'''),
        ('migrations/1.sql', '''DROP TABLE users; -- "x"'''),
        ('migrations/1.sql', '''SELECT 'raise x'; DROP TABLE "users";'''),
        ('migrations/1.py', '''log.info("DROP TABLE users")'''),
        ('migrations/2.sql', '''ALTER TABLE users DROP COLUMN email;'''),
        ('migrations/2.sql', '''DROP TABLE users;'''),
        ('db.ts', '''const n = a / b; await knex.schema.dropTable("users"); // c / d'''),
    ),
}


class NamedOrReal(unittest.TestCase):
    """The same words, named in one place and used in another."""

    def reported(self, cases):
        """What is found in each case, every one in a file of its own."""
        files = {}
        for i, (path, text) in enumerate(cases):
            folder, _, name = path.rpartition("/")
            files[f"{folder or 'src'}/{i:02}_{name}"] = "\n" + text + "\n"
        found = {f: set() for f in files}
        for kind, tier, f in scan({f: "\n" for f in files if not f.startswith("migrations/")} | {"README": "x\n"}, files):
            if kind in DANGERS:
                found[f].add((kind, tier))
        return list(found.values())

    def test_a_danger_that_is_only_named_is_not_reported(self):
        for case, got in zip(NAMED, self.reported(NAMED)):
            with self.subTest(case=case):
                self.assertEqual(got, set())

    def test_the_same_danger_in_use_keeps_its_exact_tier(self):
        for want, cases in REAL.items():
            for case, got in zip(cases, self.reported(cases)):
                with self.subTest(case=case):
                    self.assertEqual(got, set(want))

    def test_a_multi_line_string_that_cannot_be_read_whole_still_counts(self):
        """Only part of the file is in a piped diff, so nothing shows that this line is inside a docstring."""
        patch = "--- a/a.py\n+++ b/a.py\n@@ -10,2 +10,3 @@\n     Notes on the client.\n+    Pass verify=False here.\n     More.\n"
        p = Repo({"a.py": "\n"}, {}).run("-", "--json", "--all", "--no-session", stdin=patch)
        self.assertIn(("tls-disabled", "hard"), [(d["kind"], d["tier"]) for d in json.loads(p.stdout)["decisions"]])

    def test_a_real_key_in_a_pattern_is_reported_and_redacted(self):
        key = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc9Xk2"
        lines = (f'K = [\n    r"{key}",\n]', f'K = re.compile("{key}")', f'K = re.sub(r"{key}", "", x)', f'log.info("use {key}")')
        shapes = ('K = re.compile(r"sk_live_[A-Za-z0-9]{24,}")', 'K = [\n    r"\\b(?:ghp_|sk_live_)[0-9a-zA-Z]{36}\\b",\n]')
        for folder in ("src", "tests"):
            for cases, want in ((lines, {("secret-committed", "cant")}), (shapes, set())):
                files = {f"{folder}/k{i}.py": "\n" + text + "\n" for i, text in enumerate(cases)}
                p = Repo({f: "\n" for f in files}, files).run("--json", "--all", "--no-session")
                self.assertNotIn(key, p.stdout)
                found = json.loads(p.stdout)["decisions"]
                for f in files:
                    with self.subTest(f=f, text=files[f][:20]):
                        self.assertEqual({(d["kind"], d["tier"]) for d in found if d["file"] == f and d["kind"] == "secret-committed"}, want)

    def test_a_value_the_code_works_out_is_not_a_credential(self):
        worked_out = ("token = m.group(0)", "    password = values[0]", "    token = self.next1()", "    api_key = load_key2(path)",
                      "    token = parts[1].strip()")
        literal = "password = Hunter2" + "Hunter2Zq"
        python = "#!/usr/bin/env python3\n"
        for path, top, lines, want in (("a.py", "\n", worked_out, 0), ("tool", python, worked_out, 0),
                                       (".env", "\n", worked_out, 5), ("tool", "\n", worked_out, 5),   # there it may be the password
                                       ("a.py", "\n", (literal,), 1), ("tool", python, (literal,), 1)):
            with self.subTest(path=path, top=top, first=lines[0][:12]):
                got = scan({path: top}, {path: top + "\n".join(lines) + "\n"})
                self.assertEqual([(k, t) for k, t, _ in got if k == "secret-committed"], [("secret-committed", "cant")] * want)

    def test_a_script_with_no_suffix_is_read_by_its_first_line(self):
        top = "#!/usr/bin/env python3\n"
        for line, want in (('if x in ("VERIFY_NONE", "AllowAny"): n += 1', []), ("get(u, verify=False)", [("tls-disabled", "hard")])):
            got = scan({"tool": top}, {"tool": top + line + "\n"})
            self.assertEqual([(k, t) for k, t, _ in got if k in DANGERS], want)


class RetroWithAnAsk(unittest.TestCase):
    def setUp(self):
        self.repo = Repo({"a.py": "x = 1\n"}, {})
        commit(self.repo, "wip", {"a.py": "x = 1\nMAX_ROWS = 50\n"})

    def test_the_ask_is_accepted_and_said_to_be_ignored(self):
        plain = self.repo.run("--retro", "10")
        (Path(self.repo.root) / "ask.txt").write_text("set MAX_ROWS to 50", encoding="utf-8")
        for extra in (["--ask", "set MAX_ROWS to 50"], ["--ask-file", "ask.txt"]):
            p = self.repo.run("--retro", "10", *extra)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("--ask was ignored", p.stdout)
            self.assertIn("MAX_ROWS", p.stdout.split("COSTLY TO UNDO")[1])   # the ask cleared nothing
        self.assertNotIn("ignored", plain.stdout)

    def test_json_stays_json_and_says_so(self):
        p = self.repo.run("--retro", "10", "--ask", "anything", "--json")
        d = json.loads(p.stdout)
        self.assertIn("--ask was ignored", d["note"])
        self.assertEqual(len(d["catches"]), 1)
        self.assertNotIn("note", json.loads(self.repo.run("--retro", "10", "--json").stdout))

    def test_a_scan_that_fails_still_fails(self):
        self.assertEqual(self.repo.run("--retro", "10", "--ask", "x", "--since", "no-such-ref").returncode, 2)
        self.assertEqual(self.repo.run("--retro", "10", "--ask", "x", "--fail-on", "hard").returncode, 2)


OLD = 'test "$(python3 tool --version)" = "tool 0.4.0"'


class ChangedAssertions(unittest.TestCase):
    def removed(self, *new, old=OLD, step=""):
        wf = lambda lines, extra="": ("on: push\njobs:\n  a:\n    steps:\n      - name: check\n" + extra + "        run: |\n"
                                      + "".join(f"          {x}\n" for x in ("set -eu", *lines)))
        path = ".github/workflows/ci.yml"
        return "ci-weakened" in [k for k, _, _ in scan({path: wf([old])}, {path: wf(new, step)})]

    def test_an_assertion_that_was_changed_is_not_removed(self):
        for new in (
            ['test "$(python3 tool --version)" = "tool 0.5.0"'],
            ['[ "$(python3 tool --version)" = "tool 0.5.0" ]'],
            ['found="$(python3 tool --version)"', 'test "$found" = "tool $version"'],
            ['found="$(python3 tool --version)"', '[ "$found" = "tool $version" ] || exit 1'],
            ['found="$(python3 tool --version)"', 'if [ "$found" != "tool $version" ]; then', '  echo "::error::$found"',
             "  exit 1", "fi"],
        ):
            with self.subTest(new=new):
                self.assertFalse(self.removed(*new))

    def test_an_assertion_that_is_gone_or_cannot_fail_is_still_reported(self):
        cmd = 'found="$(python3 tool --version)"'
        for new in (
            ["echo done"],
            ["python3 tool --version"],
            [cmd, 'echo "$found"'],
            [cmd, '[ "$found" = "tool 0.5.0" ] || true'],
            [cmd, '[ "$found" = "tool 0.5.0" ] && echo same'],
            [cmd, '[ "$found" != "" ]'],
            [cmd, '[ "$found" = "$found" ]'],
            [cmd, '[ "$other" = "tool 0.5.0" ]'],
            [cmd, 'found="tool 0.5.0"', '[ "$found" = "tool 0.5.0" ]'],
            [cmd, 'if [ "$found" != "tool 0.5.0" ]; then', "  echo different", "fi", "exit 1"],
            [cmd, 'if [ "$found" != "tool 0.5.0" ]; then', "  echo different", "else", "  exit 1", "fi"],
            [cmd, 'if [ "$found" = "tool 0.5.0" ]; then', "  exit 1", "fi"],
            ['found="$(python3 other --version)"', '[ "$found" = "tool 0.5.0" ]'],
        ):
            with self.subTest(new=new):
                self.assertTrue(self.removed(*new))

    def test_a_replacement_in_a_step_that_may_fail_does_not_count(self):
        new = ['found="$(python3 tool --version)"', '[ "$found" = "tool 0.5.0" ]']
        self.assertFalse(self.removed(*new))
        self.assertTrue(self.removed(*new, step="        continue-on-error: true\n"))

    def test_a_comparison_does_not_stand_in_for_a_test_run(self):
        run = "npm test"
        for new in (['test "$(whoami)" = "runner"'], ["test -f package.json"], ['if [ "$CI" = "true" ]; then', "  echo ci", "fi"],
                    ["test -d node_modules && npm ci"]):
            with self.subTest(new=new):
                self.assertTrue(self.removed(*new, old=run))
        for new in (["npm test -- --ci"], ["test -f package.json && npm test"], ["if test -f package.json; then npm test; fi"]):
            with self.subTest(new=new):
                self.assertFalse(self.removed(*new, old=run))

    def test_nor_one_comparison_for_another(self):
        for new in (["npm test"], ['test "$(whoami)" = "runner"']):
            with self.subTest(new=new):
                self.assertTrue(self.removed(*new))
        for old, new in (('test "$A" = "1"', 'test "$A" = "2"'), ('test "$A" = "1"', '[ "${A}" = "2" ]'),
                         ("test -f dist/app.js", "test -f dist/app.mjs"), ("test -f a && npm test", "npm test")):
            with self.subTest(old=old, new=new):
                self.assertFalse(self.removed(new, old=old))


if __name__ == "__main__":
    unittest.main()
