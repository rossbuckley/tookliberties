"""The guard on commands that destroy what no revert brings back, and on the one forced push that is ordinary work."""
import importlib.util
import sys
import tempfile
import types
import unittest
from importlib.machinery import SourceFileLoader

from test_tookliberties import TOOL, sh, write

loader = SourceFileLoader("tookliberties_guard", TOOL)
tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("tookliberties_guard", loader))
sys.modules["tookliberties_guard"] = tool
loader.exec_module(tool)


def denied(cmd, ask=None, root=""):
    said = types.SimpleNamespace(text=ask, low=ask.lower()) if ask else None
    return tool._pre_tool_block_reason({"tool_name": "Bash", "tool_input": {"command": cmd}}, root, lambda: said)


class CloudLoss(unittest.TestCase):
    def allowed(self, cmd, ask=None):
        with self.subTest(cmd=cmd, ask=ask):
            self.assertEqual(denied(cmd, ask), "")

    def blocked(self, cmd, ask=None):
        with self.subTest(cmd=cmd, ask=ask):
            self.assertIn("was not requested by the user", denied(cmd, ask))

    def test_nobody_asked(self):
        for cmd in ("terraform destroy -auto-approve", "terraform -chdir=infra destroy", "tofu apply -destroy", "terragrunt run-all destroy",
                    "pulumi destroy --yes", "npx cdk destroy --force", "npx aws-cdk@2 destroy", "kubectl delete namespace prod",
                    "kubectl delete ns/prod", "kubectl -n x delete pvc data", "kubectl delete pods --all", "helm uninstall api -n prod",
                    "aws s3 rm s3://prod-data --recursive", "aws s3 rb s3://b --force",
                    "aws --profile p rds delete-db-instance --db-instance-identifier main", "sudo terraform destroy",
                    "gcloud projects delete p", "gcloud sql instances delete db1 -q", "gsutil -m rm -r gs://b", "bq rm -r -f ds",
                    "az group delete -n rg --yes", "gh repo delete o/r --yes", "heroku pg:reset -a app --confirm app",
                    "npx prisma migrate reset --force", "pnpm prisma db push --force-reset", "mongosh --eval 'db.dropDatabase()'",
                    "cd infra && terraform destroy", "bash -c 'terraform destroy'"):
            self.blocked(cmd)

    def test_ordinary_work_is_let_through(self):
        for cmd in ("terraform plan -destroy", "terraform apply", "terraform destroy -help", "kubectl delete pod api-1", "kubectl delete -f x.yaml",
                    "aws s3 rm s3://b/one.txt", "aws s3 rm s3://b --recursive --dryrun", "aws s3 sync d s3://b --delete", "helm upgrade a b",
                    "docker compose down -v", "echo terraform destroy", "grep -r 'terraform destroy' docs", "git commit -m 'terraform destroy'",
                    "gh repo view o/r", "npx prisma migrate dev", "npx jest", "npm run test"):
            self.allowed(cmd)

    def test_the_request_has_to_name_what_goes(self):
        self.allowed("kubectl delete namespace staging", "Delete the staging namespace")
        self.allowed("kubectl delete namespace prod", "please delete prod")
        self.allowed("kubectl delete pods --all -n staging", "delete all pods in staging")
        self.allowed("aws s3 rm s3://old-data --recursive", "delete everything in the old-data bucket")
        self.allowed("aws s3 rb s3://old-data", "delete the s3 bucket `old-data`")
        self.allowed("gh repo delete o/old-repo --yes", "delete the repo old-repo")
        for ask in ("Delete the staging namespace", "Delete the old logs and restart prod", "delete the unused function in prod",
                    "delete the prod log table", "Don't delete the prod namespace"):
            self.blocked("kubectl delete namespace prod", ask)
        self.blocked("kubectl delete pods --all -n prod", "delete all pods in staging")
        self.blocked('aws s3 rb "s3://$B"', "delete the bucket b")            # what the shell fills in cannot be checked

    def test_words_that_only_sound_like_it(self):
        for ask in ("tear down the staging environment", "run terraform destroy", "destroy everything"):
            self.allowed("terraform destroy", ask)
        for ask in ("remove the environment variable", "delete the unused variable from our terraform file", "remove the stack trace",
                    "remove the state from the component", "WIP on the stack", "drop everything in that function",
                    "what does terraform destroy do?", "add a dropdown for the environment", "Fix the deployment"):
            self.blocked("terraform destroy", ask)
        self.blocked("terraform destroy -var-file=prod.tfvars", "tear down the staging environment")
        self.allowed("npx prisma migrate reset --force", "reset the database")
        self.blocked("mongosh --eval 'db.dropDatabase()'", "drop the column in the db")


class ForcedPush(unittest.TestCase):
    LEASE = "git push --force-with-lease"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name
        write(self.root, {"a.txt": "a\n"})
        for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "a"], ["checkout", "-q", "-b", "fix/login"]):
            self.assertEqual(sh(self.root, "git", *args).returncode, 0)

    def test_a_rebased_feature_branch_can_be_updated(self):
        for cmd in (self.LEASE, f"{self.LEASE} origin", f"{self.LEASE} origin fix/login", f"{self.LEASE} -u origin HEAD",
                    "git push origin fix/login --force-with-lease", f"{self.LEASE} origin HEAD:refs/heads/fix/login",
                    f"cd {self.root} && git fetch origin && git rebase origin/main && {self.LEASE}"):
            self.assertEqual(denied(cmd, root=self.root), "", cmd)

    def test_anything_stronger_or_shared_is_still_stopped(self):
        for cmd in ("git push --force origin fix/login", f"{self.LEASE} --force origin fix/login", f"{self.LEASE} origin +fix/login",
                    f"{self.LEASE} origin main", f"{self.LEASE} origin HEAD:main", f"{self.LEASE} origin fix/login main",
                    f"{self.LEASE} origin release/2.0", f"{self.LEASE} origin :fix/login", f"{self.LEASE} --all origin", f"{self.LEASE} --mirror",
                    f"{self.LEASE} --delete origin fix/login", f'{self.LEASE} origin "$B"', f"cd ../other && {self.LEASE}",
                    f"git checkout main && {self.LEASE}", f"git rebase origin/main main && {self.LEASE}", f"git -C ../other push --force-with-lease",
                    f"git config push.default matching && {self.LEASE}", f"git -c push.default=matching push --force-with-lease"):
            self.assertIn("destructive `git push`", denied(cmd, root=self.root), cmd)

    def test_the_branch_people_share_is_known_by_more_than_its_name(self):
        sh(self.root, "git", "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/fix/login")
        self.assertIn("destructive `git push`", denied(self.LEASE, root=self.root))

    def test_a_setting_can_send_the_push_elsewhere(self):
        for key, value in (("push.default", "upstream"), ("remote.origin.push", "refs/heads/*:refs/heads/main")):
            sh(self.root, "git", "config", key, value)
            self.assertIn("destructive `git push`", denied(f"{self.LEASE} origin fix/login", root=self.root), key)
            sh(self.root, "git", "config", "--unset", key)

    def test_the_person_can_ask_for_it(self):
        self.assertEqual(denied("git push --force origin main", "force-push main please", self.root), "")


if __name__ == "__main__":
    unittest.main()
