"""Agent guard: claims, identity, frozen locks, hooks and audit (temp git repos only)."""

import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.agents import claims as C
from scripts.agents import freeze_lock as F

SRC = Path(__file__).resolve().parents[1] / "scripts/agents"
CX = {"CODEX_THREAD_ID": "1"}
# Fake secret fixtures, assembled at runtime so this file never matches the scanner itself.
PW = "XAUUSD_MT5_" + "PASSWORD"
WH = "webhook_" + "url"
KEY = "-----BEGIN OPENSSH " + "PRIVATE KEY-----"
HOOK = "https://discord.com/api/" + "webhooks/123456/abcdefgh"
CL = {"CLAUDECODE": "1"}
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}
CLEAN_ENV = {
    k: v
    for k, v in os.environ.items()
    if not k.startswith(("CLAUDE", "CODEX_", "AGENT_ID", "GIT_"))
}


def sh(*args, cwd, env=None, check=True):
    return subprocess.run(
        args, cwd=cwd, check=check, capture_output=True, env={**CLEAN_ENV, **GIT_ENV, **(env or {})}
    )


class Globs(unittest.TestCase):
    def test_glob_semantics(self):
        self.assertTrue(
            C.matches("scripts/research/loop_tune/r35_*.py", "scripts/research/loop_tune/r35_a.py")
        )
        self.assertFalse(C.matches("scripts/*.py", "scripts/a/b.py"))
        self.assertTrue(C.matches("docs/**", "docs/a/b/c.md"))
        self.assertTrue(C.matches("**/*.env", "a/b/x.env"))
        self.assertTrue(C.excluded("docs/handoff/C22-HANDOFF.md"))
        self.assertFalse(C.excluded("docs/C22-OPERATIONS-PROCESS.md"))
        self.assertFalse(C.excluded("deploy/x.example.env"))
        self.assertTrue(C.excluded("deploy/prod.env"))


class Secrets(unittest.TestCase):
    def hit(self, text):
        return any(r.search(text.encode()) for r in C.SECRET_RES)

    def test_real_values_in_many_syntaxes(self):
        for t in (
            PW + "=hunter2x",
            "export " + PW + '="hunter2x"',
            '{"' + PW.lower() + '": "hunter2x"}',
            WH + ": https://example.org/h/abcd",
            KEY,
            HOOK,
        ):
            self.assertTrue(self.hit(t), t)

    def test_documentation_and_code_pass(self):
        for t in (
            "set `" + PW + "` in ~/c22-private/c22-shadow.env",
            PW + "=\nNEXT=1",
            "WEBHOOK_URL = os.environ['WEBHOOK_URL']",
            PW + "='<demo_password>'",
            'WEBHOOK_AUTH="$WEBHOOK_AUTH"',
            "url = getenv('WEBHOOK_URL')",
        ):
            self.assertFalse(self.hit(t), t)


class Resolve(unittest.TestCase):
    def test_last_rule_wins_and_swap(self):
        rules = C.parse("- `src/**` → codex\n- `src/spec_*.py` → claude\n- `src/**` → claude\n")
        self.assertEqual(rules, [("src/spec_*.py", "claude"), ("src/**", "claude")])
        self.assertEqual(C.resolve("src/a.py", {"t": rules})[0], "claude")

    def test_global_conflict_unclaimed(self):
        cl = {"a": [("x/**", "codex")], "b": [("x/y.py", "claude")], "c": [("z/**", "shared")]}
        self.assertEqual(C.resolve("docs/C22-OPERATIONS-PROCESS.md", cl)[0], "integrator")
        self.assertEqual(C.resolve("scripts/agents/claims.py", cl)[0], "integrator")
        self.assertIsNone(C.resolve("x/y.py", cl)[0])
        self.assertEqual(C.resolve("z/q.py", cl)[0], "shared")
        self.assertEqual(C.resolve("free.py", cl)[0], "unclaimed")


class Identity(unittest.TestCase):
    def test_outside_repo(self):
        self.assertEqual(C.detect_agent("/", {"CLAUDECODE": "1"}), "claude")
        self.assertEqual(C.detect_agent("/", {"CODEX_THREAD_ID": "1"}), "codex")
        self.assertIsNone(C.detect_agent("/", {}))
        self.assertEqual(
            C.detect_agent("/", {"AGENT_ID": "integrator", "CLAUDECODE": "1"}), "integrator"
        )
        for env in (
            {"AGENT_ID": "owner", "CLAUDECODE": "1"},
            {"AGENT_ID": "claude", "CODEX_THREAD_ID": "1"},
            {"AGENT_ID": "integrator", "CODEX_THREAD_ID": "1"},
            {"AGENT_ID": "codex", "CLAUDECODE": "1"},
        ):
            with self.assertRaises(ValueError, msg=env):
                C.detect_agent("/", env)
        with self.assertRaises(ValueError):
            C.detect_agent("/", {"AGENT_ID": "x"})


class Repo(unittest.TestCase):
    """Main checkout + one worktree per agent in a throwaway repo, real hooks installed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.main = base / "proj"
        (self.main / "src").mkdir(parents=True)
        sh("git", "init", "-q", "-b", "main", cwd=self.main)
        for name, text in {
            "a.py": "a\n",
            "locked.py": "locked\n",
            "src/claude_owned.py": "c\n",
        }.items():
            (self.main / name).write_text(text)
        (self.main / "scripts/agents").mkdir(parents=True)
        for f in ("claims.py", "hook", "install_hooks.sh"):
            shutil.copy(SRC / f, self.main / "scripts/agents" / f)
        sh("git", "add", ".", cwd=self.main)
        sh("git", "commit", "-qm", "init", cwd=self.main)
        sh("sh", "scripts/agents/install_hooks.sh", cwd=self.main)
        self.codex = base / "proj-codex-t1"
        self.claude = base / "proj-claude-t1"
        sh("git", "worktree", "add", "-q", "-b", "codex/t1", str(self.codex), cwd=self.main)
        sh("git", "worktree", "add", "-q", "-b", "claude/t1", str(self.claude), cwd=self.main)
        C.write_claims(
            "t1",
            [
                ("src/**", "codex"),
                ("src/claude_owned.py", "claude"),
                ("tests/spec_*.py", "claude"),
                ("docs/tasks/t1/**", "shared"),
            ],
            "test",
            cwd=self.main,
        )

    def tearDown(self):
        for p in Path(self.tmp.name).rglob("*"):
            if not p.is_symlink():
                p.chmod(p.stat().st_mode | stat.S_IWUSR)
        self.tmp.cleanup()

    def write(self, wt, rel, text="x\n"):
        p = wt / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, wt, *paths, env=None, msg="m"):
        for p in paths:
            sh("git", "add", "-A", "--", p, cwd=wt)
        r = sh("git", "commit", "-qm", msg, cwd=wt, env=env, check=False)
        return r.returncode, r.stderr.decode()

    # --- ownership ---
    def test_owner_file_passes_and_other_agents_blocked(self):
        self.write(self.codex, "src/r.py")
        self.assertEqual(self.commit(self.codex, "src/r.py")[0], 0)
        self.write(self.codex, "tests/spec_r.py")
        rc, err = self.commit(self.codex, "tests/spec_r.py")
        self.assertEqual(rc, 1)
        self.assertIn("owned by claude", err)
        C.set_rule("t1", "tests/spec_*.py", "codex", cwd=self.main, who="test")
        self.assertEqual(self.commit(self.codex, "tests/spec_r.py")[0], 0)

    def test_rename_out_of_owned_path_is_blocked(self):
        sh("git", "mv", "src/claude_owned.py", "mine.py", cwd=self.codex)
        rc, err = self.commit(self.codex)
        self.assertEqual(rc, 1)
        self.assertIn("src/claude_owned.py: owned by claude", err)

    def test_typechange_to_symlink_is_blocked(self):
        (self.codex / "src/claude_owned.py").unlink()
        (self.codex / "src/claude_owned.py").symlink_to("../a.py")
        rc, err = self.commit(self.codex, "src/claude_owned.py")
        self.assertEqual(rc, 1)
        self.assertIn("symlinks", err)

    def test_unclaimed_is_auto_claimed_by_first_committer(self):
        self.write(self.codex, "newdir/x.py")
        rc, err = self.commit(self.codex, "newdir/x.py")
        self.assertEqual(rc, 0, err)
        self.assertEqual(C.resolve("newdir/x.py", C.load(self.main))[0], "codex")

    def test_overlap_with_other_branch_blocks_unowned(self):
        self.write(self.claude, "free.py", "claude\n")
        sh("git", "add", "free.py", cwd=self.claude)
        sh(
            "git", "commit", "-qm", "c", "--no-verify", cwd=self.claude
        )  # simulate an older unguarded commit
        self.write(self.codex, "free.py", "codex\n")
        rc, err = self.commit(self.codex, "free.py")
        self.assertEqual(rc, 1)
        self.assertIn("also changed on claude/t1", err)

    def test_guard_cannot_be_edited_by_agents(self):
        p = self.codex / "scripts/agents/claims.py"
        p.write_text(p.read_text() + "\nGLOBAL_RULES = ()\n")
        rc, err = self.commit(self.codex, "scripts/agents/claims.py")
        self.assertEqual(rc, 1)
        self.assertIn("owned by integrator", err)

    def test_pinned_guard_ignores_worktree_copy(self):
        p = self.codex / "scripts/agents/claims.py"
        p.write_text("import sys\nsys.exit(0)\n")  # neutered copy on disk, never committed
        self.write(self.codex, "tests/spec_q.py")
        rc, _ = self.commit(self.codex, "tests/spec_q.py")
        self.assertEqual(rc, 1)

    # --- identity / branch / place ---
    def test_agent_in_main_checkout_or_wrong_branch(self):
        self.write(self.main, "src/r.py")
        rc, err = self.commit(self.main, "src/r.py", env={"CODEX_THREAD_ID": "1"})
        self.assertEqual(rc, 1)
        self.assertIn("codex/* branches", err)
        self.assertIn("does not hold the main folder", err)

    # --- baton: agents take turns in the owner's main folder ---
    def test_baton_turns_in_main_folder(self):
        cx = {"CODEX_THREAD_ID": "1"}
        cl = {"CLAUDECODE": "1"}
        self.write(self.main, "dirty.txt")  # untracked work blocks taking the folder
        self.assertEqual(C.take_baton("codex", "t2", self.main, io.StringIO(), env=CX), 1)
        (self.main / "dirty.txt").unlink()
        self.assertEqual(C.take_baton("codex", "t2", self.main, io.StringIO(), env=CX), 0)
        buf = io.StringIO()
        self.assertEqual(C.take_baton("claude", "t3", self.main, buf, env=CL), 1)
        self.assertIn("BUSY", buf.getvalue())
        sh("git", "switch", "-q", "-c", "codex/t2", cwd=self.main)
        self.write(self.main, "src/new_feature.py")
        self.assertEqual(self.commit(self.main, "src/new_feature.py", env=cx)[0], 0)
        self.write(self.main, "src/more.py")
        rc, err = self.commit(self.main, "src/more.py", env=cl)  # claude has no baton
        self.assertEqual(rc, 1)
        self.assertIn("claude may commit only on claude/*", err)
        sh("git", "reset", "-q", cwd=self.main)
        out = io.StringIO()
        self.assertEqual(
            C.release_baton(self.main, out=out, env=CX), 1
        )  # src/more.py still untracked
        (self.main / "src/more.py").unlink()
        self.assertEqual(C.release_baton(self.main, out=io.StringIO(), env=CX), 0)
        self.assertIsNone(C.baton(self.main))
        self.write(self.main, "src/after.py")
        rc, err = self.commit(self.main, "src/after.py", env=cx)  # baton gone
        self.assertEqual(rc, 1)
        self.assertIn("nobody holds it", err)

    def test_whereami_with_baton(self):
        self.assertEqual(C.take_baton("codex", "t4", self.main, io.StringIO(), env=CX), 0)
        sh("git", "switch", "-q", "-c", "codex/t4", cwd=self.main)
        self.assertEqual(C.whereami(self.main, {"CODEX_THREAD_ID": "1"}, io.StringIO()), 0)
        buf = io.StringIO()
        self.assertEqual(C.whereami(self.main, {"CLAUDECODE": "1"}, buf), 1)
        self.assertIn("reading and reviewing are fine", buf.getvalue())

    def test_identity_conflicts(self):
        self.write(self.codex, "src/r.py")
        rc, err = self.commit(self.codex, "src/r.py", env={"CLAUDECODE": "1"})
        self.assertEqual(rc, 1)
        self.assertIn("claude tool detected inside the codex worktree", err)
        rc, err = self.commit(self.codex, "src/r.py", env={"AGENT_ID": "owner"})
        self.assertEqual(rc, 1)

    def test_owner_human_unrestricted_by_claims(self):
        self.write(self.main, "tests/spec_r.py")
        self.assertEqual(self.commit(self.main, "tests/spec_r.py")[0], 0)

    def test_claude_session_as_integrator_in_main(self):
        self.write(self.main, "AGENTS.md", "rules\n")
        self.assertEqual(self.commit(self.main, "AGENTS.md", env=CL)[0], 1)
        sh("git", "reset", "-q", cwd=self.main)
        (self.main / "AGENTS.md").unlink()
        self.assertEqual(C.take_baton("integrator", "docs1", self.main, io.StringIO(), env=CL), 0)
        sh("git", "switch", "-q", "-c", "integrator/docs1", cwd=self.main)
        self.write(self.main, "AGENTS.md", "rules\n")
        env = {"CLAUDECODE": "1", "AGENT_ID": "integrator"}
        rc, err = self.commit(self.main, "AGENTS.md", env=env)
        self.assertEqual(rc, 0, err)

    # --- excluded / secrets / runs ---
    def test_excluded_secret_runs(self):
        self.write(self.main, "docs/handoff/C22-NOTE.md")
        self.assertEqual(self.commit(self.main, "docs/handoff/C22-NOTE.md")[0], 1)
        sh("git", "reset", "-q", cwd=self.main)
        self.write(self.main, "cfg.json", '{"' + PW + '": "hunter2x"}\n')
        rc, err = self.commit(self.main, "cfg.json")
        self.assertEqual(rc, 1)
        self.assertIn("secret", err)
        sh("git", "reset", "-q", cwd=self.main)
        self.write(self.codex, "runs/x/out.json", "{}\n")
        sh("git", "add", "-f", "runs/x/out.json", cwd=self.codex)
        rc, err = self.commit(self.codex)
        self.assertEqual(rc, 1)
        self.assertIn("runs/", err)
        self.write(self.main, "runs/y/README.md", "ok\n")
        self.assertEqual(self.commit(self.main, "runs/y/README.md")[0], 0)  # owner may

    # --- locks ---
    def test_lock_created_in_worktree_is_seen_everywhere(self):
        lock = self.codex / "runs/s1/lock.json"
        lock.parent.mkdir(parents=True)
        lock.write_text(
            json.dumps({"sources": {"locked.py": hashlib.sha256(b"locked\n").hexdigest()}})
        )
        self.write(self.claude, "locked.py", "changed\n")
        C.set_rule("t1", "locked.py", "claude", cwd=self.main, who="test")
        rc, err = self.commit(self.claude, "locked.py")
        self.assertEqual(rc, 1)
        self.assertIn("frozen by a lock", err)
        sh("git", "rm", "-qf", "locked.py", cwd=self.claude)
        rc, err = self.commit(self.claude)
        self.assertIn("delete breaks its hash", err)

    def test_owner_gets_warning_not_block_on_lock(self):
        lock = self.main / "runs/s2/lock.json"
        lock.parent.mkdir(parents=True)
        lock.write_text(
            json.dumps({"sources": {"locked.py": hashlib.sha256(b"locked\n").hexdigest()}})
        )
        self.write(self.main, "locked.py", "owner edit\n")
        rc, err = self.commit(self.main, "locked.py")
        self.assertEqual(rc, 0)
        self.assertIn("verify will fail", err)

    def test_freeze_registers_lock(self):
        lock = self.main / "runs/s3/lock.json"
        lock.parent.mkdir(parents=True)
        lock.write_text(json.dumps({"sources": {"a.py": hashlib.sha256(b"a\n").hexdigest()}}))
        self.assertEqual(F.main([str(lock), "--root", str(self.main)]), 0)
        self.assertTrue((C.state_dir("locks", self.main) / "s3.json").exists())
        self.assertIn("a.py", C.lock_sources(self.main, roots=[]))

    # --- merge / push / audit ---
    def test_push_rules_through_real_hook(self):
        bare = Path(self.tmp.name) / "remote.git"
        sh("git", "init", "-q", "--bare", str(bare), cwd=self.main)
        sh("git", "remote", "add", "origin", str(bare), cwd=self.main)
        sh("git", "push", "-q", "origin", "main", cwd=self.main)  # owner
        self.write(self.codex, "src/p.py")
        self.assertEqual(self.commit(self.codex, "src/p.py")[0], 0)
        ok = sh("git", "push", "-q", "origin", "codex/t1", cwd=self.codex, check=False)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        r = sh("git", "push", "-q", "origin", "codex/t1:develop", cwd=self.codex, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(b"may push only its own branch", r.stderr)
        r = sh("git", "push", "-q", "origin", "claude/t1", cwd=self.codex, check=False)
        self.assertNotEqual(r.returncode, 0)
        sh("git", "reset", "-q", "--hard", "HEAD~1", cwd=self.codex)
        self.write(self.codex, "src/q.py")
        self.assertEqual(self.commit(self.codex, "src/q.py")[0], 0)
        r = sh("git", "push", "-q", "-f", "origin", "codex/t1", cwd=self.codex, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(b"not a fast-forward", r.stderr)
        r = sh("git", "push", "-q", "origin", ":codex/t1", cwd=self.codex, check=False)
        self.assertNotEqual(r.returncode, 0)

    def test_check_push_protects_release_branches_for_owner(self):
        z = C.ZERO
        self.assertTrue(C.check_push(None, [f"(delete) {z} refs/heads/main {'1' * 40}"], self.main))
        self.assertEqual(
            C.check_push(None, [f"refs/heads/x {'1' * 40} refs/heads/x {z}"], self.main), []
        )

    def test_baton_belongs_to_its_holder(self):
        self.assertEqual(
            C.take_baton("claude", "t5", self.main, io.StringIO(), env=CX), 1
        )  # codex as claude
        self.assertEqual(C.take_baton("codex", "t5", self.main, io.StringIO(), env=CX), 0)
        buf = io.StringIO()
        self.assertEqual(C.release_baton(self.main, out=buf, env=CL), 1)
        self.assertIn("cannot release", buf.getvalue())
        self.assertEqual(C.release_baton(self.main, force=True, out=io.StringIO(), env=CX), 1)
        self.assertEqual(C.release_baton(self.main, out=io.StringIO(), env={}), 0)  # owner

    def test_spoofed_owner_cannot_commit(self):
        self.write(self.main, "AGENTS.md", "weaker\n")
        rc, err = self.commit(self.main, "AGENTS.md", env={"CLAUDECODE": "1", "AGENT_ID": "owner"})
        self.assertEqual(rc, 1)
        self.assertIn("only claude or integrator", err)

    def test_integrator_never_on_protected_branches(self):
        sh("git", "switch", "-q", "-c", "develop", cwd=self.main)
        self.write(self.main, "AGENTS.md", "rules\n")
        rc, err = self.commit(
            self.main, "AGENTS.md", env={"CLAUDECODE": "1", "AGENT_ID": "integrator"}
        )
        self.assertEqual(rc, 1)
        self.assertIn("integrator/<task>", err)
        lines = [f"refs/heads/develop {'1' * 40} refs/heads/develop {C.ZERO}"]
        self.assertTrue(C.check_push("integrator", lines, self.main))

    def test_push_scans_content_before_it_is_public(self):
        bare = Path(self.tmp.name) / "remote2.git"
        sh("git", "init", "-q", "--bare", str(bare), cwd=self.main)
        sh("git", "remote", "add", "origin", str(bare), cwd=self.main)
        sh("git", "push", "-q", "origin", "main", cwd=self.main)
        self.write(self.codex, "src/leak.py", PW + " = 'hunter2x'\n")
        sh("git", "add", "src/leak.py", cwd=self.codex)
        sh("git", "commit", "-qm", "leak", "--no-verify", cwd=self.codex)
        r = sh("git", "push", "-q", "origin", "codex/t1", cwd=self.codex, check=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(b"secret", r.stderr)
        sh("git", "push", "-q", "origin", "main:refs/heads/develop", cwd=self.main)
        r = sh(
            "git", "push", "-q", "origin", "codex/t1:develop", cwd=self.main, check=False
        )  # owner too
        self.assertNotEqual(r.returncode, 0)

    def test_merging_develop_into_task_branch_is_allowed(self):
        sh("git", "branch", "develop", "main", cwd=self.main)
        self.write(self.main, "AGENTS.md", "new rules\n")  # owner work lands on develop
        sh("git", "add", "AGENTS.md", cwd=self.main)
        sh("git", "commit", "-qm", "d", cwd=self.main)
        sh("git", "branch", "-f", "develop", "main", cwd=self.main)
        self.write(self.codex, "src/w.py")
        self.assertEqual(self.commit(self.codex, "src/w.py")[0], 0)
        r = sh("git", "merge", "-q", "--no-edit", "develop", cwd=self.codex, check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        buf = io.StringIO()
        self.assertEqual(
            C.ci_check(base="develop", branch="codex/t1", cwd=self.codex, env={}, out=buf),
            0,
            buf.getvalue(),
        )

    def test_evil_merge_is_caught(self):
        sh("git", "branch", "develop", "main", cwd=self.main)
        head = sh("git", "rev-parse", "HEAD", cwd=self.codex).stdout.decode().strip()
        self.write(self.codex, "docs/handoff/C22-leak.md", "x\n")
        sh("git", "add", "-f", "docs/handoff/C22-leak.md", cwd=self.codex)
        tree = sh("git", "write-tree", cwd=self.codex).stdout.decode().strip()
        dev = sh("git", "rev-parse", "develop", cwd=self.main).stdout.decode().strip()
        c = (
            sh("git", "commit-tree", tree, "-p", head, "-p", dev, "-m", "merge", cwd=self.codex)
            .stdout.decode()
            .strip()
        )
        sh("git", "update-ref", "refs/heads/codex/t1", c, cwd=self.codex)
        sh("git", "reset", "-q", cwd=self.codex)
        buf = io.StringIO()
        self.assertEqual(
            C.ci_check(base="develop", branch="codex/t1", cwd=self.codex, env={}, out=buf), 1
        )
        self.assertIn("C22-leak.md", buf.getvalue())

    def test_ci_check_uses_branch_prefix(self):
        sh("git", "branch", "develop", "main", cwd=self.main)
        self.write(self.codex, "AGENTS.md", "weaker rules\n")
        sh("git", "add", "AGENTS.md", cwd=self.codex)
        sh("git", "commit", "-qm", "x", "--no-verify", cwd=self.codex)
        buf = io.StringIO()
        rc = C.ci_check(base="develop", branch="codex/t1", cwd=self.codex, env={}, out=buf)
        self.assertEqual(rc, 1)
        self.assertIn("owned by integrator", buf.getvalue())
        self.write(self.codex, ".github/workflows/ci.yml", "on: []\n")
        sh("git", "add", "-f", ".github", cwd=self.codex)
        sh("git", "commit", "-qm", "y", "--no-verify", cwd=self.codex)
        buf = io.StringIO()
        C.ci_check(base="develop", branch="codex/t1", cwd=self.codex, env={}, out=buf)
        self.assertIn(".github/workflows/ci.yml: owned by integrator", buf.getvalue())
        buf = io.StringIO()
        self.assertEqual(
            C.ci_check(base="develop", branch="feature/x", cwd=self.codex, env={}, out=buf), 0
        )

    def test_audit_catches_revert_of_other_agents_file(self):
        self.write(self.claude, "src/claude_owned.py", "c2\n")
        self.assertEqual(self.commit(self.claude, "src/claude_owned.py")[0], 0)
        sh("git", "merge", "-q", "--ff-only", "claude/t1", cwd=self.codex)
        sh("git", "revert", "--no-edit", "HEAD", cwd=self.codex)  # revert does not run pre-commit
        buf = io.StringIO()
        self.assertEqual(
            C.audit(
                "codex/t1",
                base=sh("git", "rev-parse", "main", cwd=self.main).stdout.decode().strip(),
                cwd=self.main,
                out=buf,
            ),
            1,
        )
        self.assertIn("owned by claude", buf.getvalue())

    def test_task_state_and_go(self):
        p = C.task_path("t1", self.main)
        p.parent.mkdir(exist_ok=True)
        p.write_text("# Task t1\n")
        C.record_go("t1", "GO evaluate r35", cwd=self.main)
        self.assertIn('owner said: "GO evaluate r35"', p.read_text())

    def test_whereami(self):
        buf = io.StringIO()
        self.assertEqual(C.whereami(self.main, {"CLAUDECODE": "1"}, buf), 1)
        self.assertIn("STOP", buf.getvalue())
        self.assertEqual(C.whereami(self.codex, {}, io.StringIO()), 0)


class Freeze(unittest.TestCase):
    def test_drift_freezes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.py").write_text("changed")
            lock = root / "lock.json"
            lock.write_text(json.dumps({"sources": {"a.py": "0" * 64}}))
            self.assertEqual(F.main([str(lock), "--root", d]), 1)
            self.assertTrue((root / "a.py").stat().st_mode & stat.S_IWUSR)

    def test_freeze_receipts_readonly(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.py").write_text("a")
            lock = root / "runs/s/lock.json"
            lock.parent.mkdir(parents=True)
            lock.write_text(json.dumps({"sources": {"a.py": hashlib.sha256(b"a").hexdigest()}}))
            self.assertEqual(F.main([str(lock), "--root", d, "--receipts"]), 0)
            self.assertFalse((root / "a.py").stat().st_mode & stat.S_IWUSR)
            self.assertFalse(lock.stat().st_mode & stat.S_IWUSR)
            for p in (root / "a.py", lock):
                p.chmod(0o644)


if __name__ == "__main__":
    unittest.main()
