"""python -m unittest discover -s tests  (from the repo root)

batch-2026-12-01.log: the night before, the PERM post was committed but its
push failed. GitHub then marked post106 published, and the 2 AM
`git pull --rebase --autostash` stopped on a conflict in the inmigraforma
queue - the new post sat right after the line GitHub changed - leaving the
repo half-rebased and generating nothing. queue_merge keeps both sides of a
queue conflict and undoes the update on anything it can't settle.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import queue_merge as qm  # noqa: E402


def post(pid, day, status="queued", **kw):
    return {"id": pid, "date": day, "slides": [], "caption": pid,
            "status": status, **kw}


class MergeQueues(unittest.TestCase):
    def test_keeps_github_status_and_adds_local_post(self):
        up = {"posts": [post("post106-a", "2026-11-30", "published",
                             published_on="2026-12-01")]}
        local = {"posts": [post("post106-a", "2026-11-30"),
                           post("post107-perm", "2026-12-01")]}
        got = qm.merge_queues(up, local)["posts"]
        self.assertEqual([p["id"] for p in got], ["post106-a", "post107-perm"])
        self.assertEqual(got[0]["status"], "published")

    def test_refuses_a_post_number_github_already_used(self):
        up = {"posts": [post("post107-other", "2026-12-01")]}
        local = {"posts": [post("post107-perm", "2026-12-02")]}
        with self.assertRaises(qm.MergeRefused):
            qm.merge_queues(up, local)

    def test_refuses_a_date_github_already_holds(self):
        up = {"posts": [post("post107-other", "2026-12-01")]}
        local = {"posts": [post("post108-perm", "2026-12-01")]}
        with self.assertRaises(qm.MergeRefused):
            qm.merge_queues(up, local)

    def test_retired_post_date_does_not_block(self):
        up = {"posts": [post("post107-old", "2026-12-01", "retired")]}
        local = {"posts": [post("post108-new", "2026-12-01")]}
        self.assertEqual(len(qm.merge_queues(up, local)["posts"]), 2)


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


QUEUE = "accounts/inmigraforma/queue/schedule.json"


def write_queue(repo, posts):
    path = os.path.join(repo, QUEUE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"posts": posts}, f, indent=2)


@unittest.skipUnless(shutil.which("git"), "needs git")
class PullAfterAFailedPush(unittest.TestCase):
    """The 2026-12-01 morning, replayed in a scratch repo."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        hub, pc = os.path.join(self.tmp, "hub"), os.path.join(self.tmp, "pc")
        git(self.tmp, "init", "-q", "--bare", "-b", "main", hub)
        git(self.tmp, "clone", "-q", hub, pc)
        for r in (pc,):
            git(r, "config", "user.email", "t@t")
            git(r, "config", "user.name", "t")
        git(pc, "checkout", "-q", "-b", "main")
        write_queue(pc, [post("post106-a", "2026-11-30")])
        open(os.path.join(pc, "README"), "w").write("x\n")
        git(pc, "add", ".")
        git(pc, "commit", "-qm", "base")
        git(pc, "push", "-q", "-u", "origin", "main")
        # GitHub marks post106 published ...
        other = os.path.join(self.tmp, "actions")
        git(self.tmp, "clone", "-q", hub, other)
        git(other, "config", "user.email", "t@t")
        git(other, "config", "user.name", "t")
        write_queue(other, [post("post106-a", "2026-11-30", "published")])
        git(other, "commit", "-qam", "mark post published")
        git(other, "push", "-q")
        # ... while the PC holds an unpushed post107 and a stray edit.
        write_queue(pc, [post("post106-a", "2026-11-30"),
                         post("post107-perm", "2026-12-01")])
        git(pc, "commit", "-qam", "generated batch")
        open(os.path.join(pc, "README"), "a").write("stray\n")
        self.pc, self.other = pc, other
        self.patch = mock.patch.object(qm, "REPO", pc)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def queue(self):
        with open(os.path.join(self.pc, QUEUE), encoding="utf-8") as f:
            return {p["id"]: p["status"] for p in json.load(f)["posts"]}

    def test_pull_keeps_both_entries(self):
        qm.pull(lambda m: None)
        self.assertFalse(qm.rebase_in_progress())
        self.assertEqual(self.queue(), {"post106-a": "published",
                                        "post107-perm": "queued"})
        with open(os.path.join(self.pc, "README")) as f:
            self.assertIn("stray", f.read())          # autostash came back

    def test_finishes_a_rebase_left_half_way(self):
        subprocess.run(["git", "pull", "--rebase", "--autostash"],
                       cwd=self.pc, capture_output=True)
        self.assertTrue(qm.rebase_in_progress())     # the state on Dec 1
        qm.pull(lambda m: None)
        self.assertFalse(qm.rebase_in_progress())
        self.assertEqual(self.queue()["post107-perm"], "queued")

    def test_code_conflict_is_undone_not_guessed(self):
        open(os.path.join(self.other, "README"), "w").write("theirs\n")
        git(self.other, "commit", "-qam", "code")
        git(self.other, "push", "-q")
        open(os.path.join(self.pc, "README"), "w").write("mine\n")
        git(self.pc, "commit", "-qam", "local code")
        with self.assertRaises(qm.MergeRefused):
            qm.pull(lambda m: None)
        self.assertFalse(qm.rebase_in_progress())
        log = subprocess.run(["git", "log", "--format=%s"], cwd=self.pc,
                             capture_output=True, text=True).stdout
        self.assertIn("generated batch", log)          # local commit kept


if __name__ == "__main__":
    unittest.main()
