"""A word about access in a name or a string is not a check, and every check beside it still is one."""
import json
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

from test_tookliberties import GIT_ENV, TOOL


def lost(path, old, new=""):
    """What is reported as a removed check when `old` becomes `new`."""
    a, b = old.split("\n"), new.split("\n") if new else []
    diff = (f"diff --git a/src/{path} b/src/{path}\n--- a/src/{path}\n+++ b/src/{path}\n@@ -1,{len(a) + 2} +1,{len(b) + 2} @@\n first = 1;\n"
            + "".join(f"-{x}\n" for x in a) + "".join(f"+{x}\n" for x in b) + " last();\n")
    p = subprocess.run([sys.executable, TOOL, "-", "--no-session", "--json", "--all"], input=diff, capture_output=True, text=True, env=GIT_ENV)
    return [(d["kind"], d["tier"]) for d in json.loads(p.stdout)["decisions"] if d["kind"] in ("auth-removed", "auth-bypassed")]


# (file, a mention that went, the check it could be taken for). Each mention was reported in a public or a private commit.
PAIRS = [
    ("a.go", "\tswitch NormalizePermissionPolicy(policy) {", "\tif !HasPermission(user, policy) {\n\t\treturn ErrForbidden"),
    ("a.swift", "        self.model = RateLimitModel(configuration: c)", "        try checkRateLimit(request)"),
    ("a.ts", "  const roles = pick(input, loadActorAcl)", "  await assertActorAcl(input)"),
    ("a.ts", "const aclByTenant = new Map<string, Promise<ActorAcl>>()", "const user = acl.check(req)"),
    ("a.py", "    auth_capability = action.capability", "    auth.require_capability(action)"),
    ("a.swift", "    case missingAuthTokenSigningKeys", "    guard authToken.isValid else { throw Denied() }"),
    ("a.ts", "  const literal = ts.isPropertyAccessExpression(node) && node.name", "  const allowed = canAccess(user) && node.name"),
    ("a.py", '    lines.append("      - my_custom_authorize")', "    my_custom_authorize(request)"),
    ("a.py", '    message="assert-style guard authorizes by the action name",', "    authorizes(user, action)"),
    ("a.py", '    "ProtectedResource", "GateAuthorization", "ALLOW",', "    raise PermissionError(reason)"),
    ("a.py", "claude execution is off. Codex is the authenticated provider for live runs.", "@authenticated"),
    ("a.ts", '  report({ operation: "validateTokenError" })', "  validateToken(token)"),
    ("a.tsx", "      {status} Existing authorised research connections", "      {user.isAuthorised && <Research />}"),
    ("rules.json", '    "requires_role",', '    ".read": "auth != null",'),
    ("ci.yml", "      - name: Set up npm auth", "permissions:\n  contents: read"),
    ("a.ts", "  if (code) return [400, 401, 403, 404].includes(code);", "  if (!user) return res.status(401).end();"),
    ("a.ts", "  if (disableTls) return { rejectUnauthorized: false };", "  if (!session) throw new Unauthorized();"),
]
# Checks that are written as a string, a bare name or a type
CHECKS = [
    ("a.js", "router.get('/me', authUser, me);", "router.get('/me', me);"),
    ("a.ts", "export default withAuthorization(Page);", "export default Page;"),
    ("a.ts", "  canActivate: [AuthGuard],", ""),
    ("a.ts", "  const agent = new Agent({ rejectUnauthorized: true });", "  const agent = new Agent({});"),
    ("a.tsx", "<RequireAuth><Admin /></RequireAuth>", "<Admin />"),
    ("a.py", "class V(LoginRequiredMixin, PermissionRequiredMixin, View):", "class V(View):"),
    ("a.py", "    'django.contrib.auth.middleware.AuthenticationMiddleware',", ""),
    ("a.py", "        'rest_framework.permissions.IsAuthenticated',", ""),
    ("a.rb", "  before_action :authenticate_user!", ""),
    ("a.php", "Route::group(['middleware' => ['auth', 'can:admin']], function () {", "Route::group([], function () {"),
    ("A.java", "    @PreAuthorize(\"hasRole('ADMIN')\")", ""),
    ("A.cs", '    [Authorize(Roles = "Admin")]', ""),
    ("a.go", '\tmux.Handle("/x", requireAuth(h))', '\tmux.Handle("/x", h)'),
    ("openapi.json", '      "security": [{"bearerAuth": []}],', ""),
    ("p.sql", "CREATE POLICY own ON t FOR SELECT TO authenticated USING (auth.uid() = id);", ""),
]


class AuthWords(unittest.TestCase):
    def test_a_mention_is_not_a_check_and_the_check_beside_it_is(self):
        with ThreadPoolExecutor(4) as pool:
            mentions = list(pool.map(lambda p: lost(p[0], p[1]), PAIRS))
            checks = list(pool.map(lambda p: lost(p[0], p[2]), PAIRS))
        for (path, mention, check), a, b in zip(PAIRS, mentions, checks):
            with self.subTest(mention=mention):
                self.assertEqual(a, [])
            with self.subTest(check=check):
                self.assertTrue(b and b[0] == ("auth-removed", "hard"), b)

    def test_checks_written_as_strings_names_and_types(self):
        with ThreadPoolExecutor(4) as pool:
            got = list(pool.map(lambda p: lost(*p), CHECKS))
        for (path, old, _), found in zip(CHECKS, got):
            with self.subTest(check=old):
                self.assertTrue(any(tier in ("hard", "cant") for _, tier in found), found)


if __name__ == "__main__":
    unittest.main()
