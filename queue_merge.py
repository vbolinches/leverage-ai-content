#!/usr/bin/env python3
"""Bring this PC up to date with GitHub without losing a queued post.

Two writers touch accounts/<slug>/queue/schedule.json: this PC appends new
posts at night, and the publish workflow marks posts published on GitHub.
When a night's push fails, the local commit waits here while GitHub marks the
day's post published, and the next `git pull --rebase` stops on a conflict:
the appended post sits right after the post GitHub just changed. On
2026-12-01 that left this repo half-rebased, nothing was generated, and the
PERM post written the night before never reached GitHub.

The two edits never really clash - the publisher only changes posts that
already exist, the generator only adds new ones - so the queue is merged by
post id: every post GitHub has, as GitHub has it, plus the posts only this PC
has. Anything else that conflicts (code, a post number or date already taken
on GitHub) is not guessed at: the rebase is aborted, the local commits stay,
and the error says so.

    python queue_merge.py            # finish/redo the update, push nothing
    python queue_merge.py --push     # then push (signs in to GitHub if asked)
"""
import argparse, json, os, re, subprocess, sys

REPO = os.path.dirname(os.path.abspath(__file__))
QUEUE_PATH = re.compile(r"^accounts/[^/]+/queue/schedule\.json$")


class MergeRefused(RuntimeError):
    pass


def _num(post_id):
    m = re.match(r"post(\d+)", post_id)
    return int(m.group(1)) if m else None


def merge_queues(upstream, local):
    """GitHub's queue plus the posts only the local side has, in that order."""
    have = {p["id"] for p in upstream["posts"]}
    nums = {_num(p["id"]) for p in upstream["posts"]} - {None}
    taken = {p["date"] for p in upstream["posts"]
             if p.get("status") in ("queued", "published")}
    merged = dict(upstream)
    merged["posts"] = list(upstream["posts"])
    for p in local["posts"]:
        if p["id"] in have:
            continue
        if _num(p["id"]) in nums:
            raise MergeRefused(f"{p['id']}: that post number is already on "
                               f"GitHub under another name")
        if p.get("status") in ("queued", "published") and p["date"] in taken:
            raise MergeRefused(f"{p['id']}: {p['date']} is already taken on "
                               f"GitHub")
        merged["posts"].append(p)
        have.add(p["id"])
    return merged


def _git(args, say, check=True, env=None):
    proc = subprocess.run(["git", *args], cwd=REPO, capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          env={**os.environ, **(env or {})},
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = (proc.stdout + proc.stderr).rstrip()
    say(f"$ git {' '.join(args)}" + (f"\n{out}" if out else ""))
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {args[0]} exited {proc.returncode}")
    return proc.returncode, proc.stdout


def rebase_in_progress():
    for d in ("rebase-merge", "rebase-apply"):
        path = subprocess.run(["git", "rev-parse", "--git-path", d], cwd=REPO,
                              capture_output=True, text=True).stdout.strip()
        if path and os.path.isdir(os.path.join(REPO, path)):
            return True
    return False


def _stage(n, path):
    proc = subprocess.run(["git", "show", f":{n}:{path}"], cwd=REPO,
                          capture_output=True)
    return json.loads(proc.stdout.decode("utf-8")) if proc.returncode == 0 else None


def _abort(say, why):
    _git(["rebase", "--abort"], say, check=False)
    raise MergeRefused(f"{why} - update stopped and undone; the local commits "
                       f"are kept")


def finish_rebase(say):
    """Settle queue conflicts commit by commit until the rebase is done."""
    for _ in range(50):
        if not rebase_in_progress():
            return
        _, out = _git(["diff", "--name-only", "--diff-filter=U"], say)
        files = [f for f in out.splitlines() if f.strip()]
        other = [f for f in files if not QUEUE_PATH.match(f)]
        if other:
            _abort(say, f"conflict outside the queue ({', '.join(other)})")
        for path in files:
            upstream, local = _stage(2, path), _stage(3, path)
            try:
                merged = merge_queues(upstream or {"posts": []},
                                      local or {"posts": []})
            except (MergeRefused, KeyError, ValueError) as e:
                _abort(say, f"{path}: {e}")
            with open(os.path.join(REPO, path), "w", encoding="utf-8",
                      newline="\n") as f:
                json.dump(merged, f, indent=2, ensure_ascii=False)
            _git(["add", "--", path], say)
            say(f"merged {path}: kept GitHub's posts and added "
                f"{len(merged['posts']) - len((upstream or {'posts': []})['posts'])} "
                f"from this PC")
        code, _ = _git(["rebase", "--continue"], say, check=False,
                       env={"GIT_EDITOR": "true"})
        if code != 0 and not rebase_in_progress():
            raise RuntimeError("git rebase --continue failed")
    _abort(say, "rebase did not finish after 50 steps")


def pull(say):
    """`git pull --rebase --autostash` that settles queue conflicts itself."""
    if rebase_in_progress():
        say("an earlier update stopped half-way; finishing it")
        finish_rebase(say)
    code, _ = _git(["pull", "--rebase", "--autostash"], say, check=False)
    if code == 0:
        return
    if not rebase_in_progress():
        raise RuntimeError(f"git pull exited {code}")
    finish_rebase(say)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--push", action="store_true",
                    help="push when up to date (GitHub may ask you to sign in)")
    a = ap.parse_args()
    say = lambda m: print(m, flush=True)
    try:
        pull(say)
    except (MergeRefused, RuntimeError) as e:
        print(f"STOPPED: {e}", flush=True)
        return 1
    _git(["log", "--oneline", "-5"], say)
    if a.push:
        code, _ = _git(["push"], say, check=False)
        if code:
            print("STOPPED: push failed - see above", flush=True)
            return 1
        print("done: up to date and pushed", flush=True)
    else:
        print("done: up to date; run `git push` to upload", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
