"""Test actual independent CLI processes sharing a Git worktree mailbox."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from scs_design import coord

ROOT = Path(__file__).resolve().parents[1]


class WorktreeCoord(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-b", "main")
        (self.repo / "sample.txt").write_text("synthetic\n")
        self.git("add", "sample.txt")
        self.git("-c","user.name=Test","-c","user.email=test@example.com","commit","-m","baseline")
        self.a, self.b = self.root / "alpha", self.root / "beta"
        self.git("worktree","add","-b","chatgpt/test",str(self.a),"main")
        self.git("worktree","add","-b","claude/test",str(self.b),"main")
        self.env = {**os.environ, "PYTHONPATH":str(ROOT)}

    def git(self,*args,cwd=None):
        return subprocess.run(["git",*args],cwd=cwd or self.repo,check=True,capture_output=True,text=True).stdout.strip()

    def call(self,who,*args,ok=True,session=True):
        actor,path = ("chatgpt",self.a) if who=="a" else ("claude",self.b)
        cmd=[sys.executable,"-m","scs_design.coord","--actor",actor]
        if session: cmd += ["--session",actor+"-01"]
        r=subprocess.run(cmd+list(args),cwd=path,env=self.env,capture_output=True,text=True,timeout=12)
        if ok:
            self.assertEqual(r.returncode,0,r.stderr)
            return json.loads(r.stdout)
        self.assertNotEqual(r.returncode,0,r.stdout)
        return r.stderr

    def request(self,key="review-01",summary="Check sample change"):
        return self.call("a","send","--to","claude","--task","task-test","--key",key,
                         "--kind","REVIEW_REQUEST","--summary",summary,"--next","Inspect diff",
                         "--evidence","file:sample.txt","--path","sample.txt")

    def test_actual_worktree_delivery_wait_ack_and_no_git_files(self):
        cmd=[sys.executable,"-m","scs_design.coord","--actor","claude","inbox","--wait","5"]
        proc=subprocess.Popen(cmd,cwd=self.b,env=self.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            sent=self.request()
            out,err=proc.communicate(timeout=8)
            self.assertEqual(proc.returncode,0,err)
            msg=json.loads(out)["messages"][0]
            self.assertEqual((msg["id"],msg["from"],msg["to"]),(sent["id"],"chatgpt","claude"))
        finally:
            if proc.poll() is None: proc.kill();proc.communicate()
        self.assertEqual(self.call("b","inbox")["messages"][0]["id"],sent["id"])
        self.call("a","ack",str(sent["id"]),ok=False)
        self.call("b","ack",str(sent["id"]))
        self.assertEqual(self.call("b","inbox")["messages"],[])
        self.assertEqual(self.git("status","--porcelain",cwd=self.a),"")
        self.assertTrue((self.repo/".git"/"scs-coord-v1"/"mailbox.sqlite3").exists())

    def test_conflicting_and_disjoint_path_claims(self):
        self.call("a","claim","task-alpha","--path","docs")
        self.assertTrue(self.call("a","claim","task-alpha","--path","docs")["duplicate"])
        self.assertIn("Conflict",self.call("b","claim","task-beta","--path","docs/spec.md",ok=False))
        self.call("b","claim","task-beta","--path","sample.txt")
        self.call("b","release","task-alpha",ok=False)
        self.call("a","release","task-alpha")
        self.call("b","claim","task-new","--path","docs")
        self.assertEqual(self.call("a","status")["active"],2)

    def test_two_concurrent_claims_have_one_winner(self):
        # Initialize once; then two independent processes race for the same path.
        self.call("a","status")
        jobs=[]
        for actor,where in [("chatgpt",self.a),("claude",self.b)]:
            jobs.append(subprocess.Popen([sys.executable,"-m","scs_design.coord","--actor",actor,"--session",actor+"-race","claim","task-"+actor,"--path","sample.txt"],
                                         cwd=where,env=self.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True))
        outcomes=[p.communicate(timeout=10) for p in jobs]
        self.assertEqual(sorted(p.returncode for p in jobs),[0,2],outcomes)

    def test_review_same_task_baseline_and_independent_peer(self):
        mid=self.request()["id"]
        self.assertEqual(self.call("a","triage",str(mid))["status"],"PENDING_INDEPENDENT_REVIEW")
        args=["send","--to","chatgpt","--task","task-test","--key","reply-01","--kind","REVIEW",
              "--reply-to",str(mid),"--position","CHALLENGE","--summary","Missing test evidence","--next","Run test",
              "--evidence","file:sample.txt"]
        self.call("b",*args,"--baseline","b"*40,ok=False)
        result=self.call("b",*args)
        self.assertEqual(self.call("a","triage",str(mid))["status"],"DISPUTED")
        self.assertEqual(self.call("b",*args)["id"],result["id"])
        changed=[("reply-02" if x=="reply-01" else x) for x in args]
        self.call("b",*changed,ok=False)

    def test_support_is_not_authority(self):
        mid=self.request()["id"]
        self.call("b","send","--to","chatgpt","--task","task-test","--key","support-01","--kind","REVIEW",
                  "--reply-to",str(mid),"--position","SUPPORT","--summary","Source matches","--next","Verify result",
                  "--evidence","file:sample.txt")
        r=self.call("a","triage",str(mid))
        self.assertEqual(r["status"],"AGREED_PENDING_VERIFICATION")
        self.assertEqual(r["authority"],"advisory-only")

    def test_retries_are_idempotent_and_changed_message_rejected(self):
        first=self.request()
        self.assertEqual(self.request(),{"id":first["id"],"duplicate":True})
        self.assertIn("Idempotency",self.call("a","send","--to","claude","--task","task-test","--key","review-01",
                    "--kind","REVIEW_REQUEST","--summary","Different","--next","Inspect diff",
                    "--evidence","file:sample.txt","--path","sample.txt",ok=False))

    def test_guard_includes_committed_and_untracked_changes(self):
        self.call("a","claim","task-alpha","--path","sample.txt")
        (self.a/"sample.txt").write_text("new\n")
        self.assertEqual(self.call("a","guard","task-alpha")["changed"],1)
        (self.a/"other.txt").write_text("unclaimed\n")
        self.assertIn("Unclaimed",self.call("a","guard","task-alpha",ok=False))
        self.git("add","other.txt",cwd=self.a)
        self.git("-c","user.name=Test","-c","user.email=test@example.com","commit","-m","unclaimed",cwd=self.a)
        self.assertIn("other.txt",self.call("a","guard","task-alpha",ok=False))

    def test_privacy_and_invalid_scope(self):
        self.call("a","claim","task-alpha","--path","../private",ok=False)
        address="person" + "@" + "private.test"
        out=self.call("a","send","--to","claude","--task","task-alpha","--key","private-01",
                      "--kind","REQUEST","--summary",address,ok=False)
        self.assertIn("privacy scanner",out)
        self.assertNotIn(address,out)
        self.assertEqual(self.call("b","inbox")["messages"],[])

    def test_status_defaults_to_small_scope_preview(self):
        args=[]
        for i in range(6): args.extend(["--path",f"docs/file-{i}"])
        self.call("a","claim","task-alpha",*args)
        preview=self.call("b","status")["claims"][0]
        self.assertEqual((len(preview["paths"]),preview["path_count"]),(3,6))
        exact=self.call("b","status","--task","task-alpha")["claims"][0]
        self.assertEqual(len(exact["paths"]),6)

    def test_unread_is_bounded_and_actor_scoped(self):
        for i in range(7): self.request("review-"+str(i+10))
        self.assertEqual(len(self.call("b","inbox")["messages"]),1)
        self.assertEqual(len(self.call("b","inbox","--limit","5")["messages"]),5)
        self.assertEqual(len(self.call("b","inbox","--limit","1")["messages"]),1)
        self.assertEqual(self.call("a","inbox")["messages"],[])


class LeaseExpiry(unittest.TestCase):
    def test_expiry_and_stale_owner_cannot_renew(self):
        conn=sqlite3.connect(":memory:",isolation_level=None)
        conn.row_factory=sqlite3.Row
        conn.executescript(coord.SCHEMA)
        s=("topic","/tmp/worktree-a","a"*40); t=("other","/tmp/worktree-b","a"*40)
        coord.claim(conn,"chatgpt","chat-01","task-one",["docs"],30,s,now=100)
        coord.claim(conn,"claude","claude-01","task-one",["docs"],30,t,now=131)
        with self.assertRaises(ValueError):
            coord.change_lease(conn,"chatgpt","chat-01","task-one",s,30,now=132)
        self.assertEqual(coord.status(conn,"chatgpt")["unread"],0)
        conn.close()


if __name__ == "__main__":
    unittest.main()
