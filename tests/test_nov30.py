"""python -m unittest discover -s tests  (from the repo root)

batch-2026-11-30.log: inmigraforma wrote the PERM post, then `git push` sat
in Git Credential Manager's sign-in window from 04:12 to 07:47 and failed
("User cancelled dialog"); leverageai's push failed the same way. The push
now runs with prompts off, so it fails at once with the fix in the message.
"""
import io
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import run_local_batch as rlb  # noqa: E402


class PushNeverWaitsForAPerson(unittest.TestCase):
    def _commit_push(self, push_rc):
        calls = []

        def run(cmd, log, env=None, check=True):
            calls.append((cmd, env))
            if cmd[:2] == ["git", "diff"]:
                return 1                      # something staged
            if cmd[:2] == ["git", "push"] and push_rc:
                raise RuntimeError(f"git exited {push_rc}")
            return 0

        with mock.patch.object(rlb, "run", run), \
                mock.patch.object(rlb, "update",
                                  lambda log: calls.append((["update"], None))), \
                mock.patch.object(rlb, "say", lambda *a, **k: None):
            try:
                rlb.commit_push("generated batch", io.StringIO())
                err = None
            except RuntimeError as e:
                err = str(e)
        return calls, err

    def test_push_has_prompts_off(self):
        calls, err = self._commit_push(0)
        self.assertIsNone(err)
        env = [e for c, e in calls if c[:2] == ["git", "push"]][0]
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
        self.assertEqual(env["GCM_INTERACTIVE"], "never")

    def test_failed_push_says_what_to_do(self):
        calls, err = self._commit_push(128)
        self.assertIn("git exited 128", err)
        self.assertIn("sign in", err)
        self.assertIn("kept", err)

    def test_updates_before_push(self):
        calls, _ = self._commit_push(0)
        names = [c[0] if c[0] == "update" else " ".join(c[:2]) for c, _ in calls]
        self.assertLess(names.index("update"), names.index("git push"))


if __name__ == "__main__":
    unittest.main()
