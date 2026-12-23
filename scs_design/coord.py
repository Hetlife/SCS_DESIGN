"""Local, advisory repo coordination. No model/network calls or action execution."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import subprocess
import time

from tools.check import private_words, scan

IDENT = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{1,63}$")
KEY = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{2,95}$")
REF = re.compile(r"^[a-zA-Z0-9._:/#@-]{3,180}$")
KINDS = {"REQUEST", "RESULT", "BLOCKER", "REVIEW_REQUEST", "REVIEW"}
POSITIONS = {"SUPPORT", "CHALLENGE", "UNCERTAIN"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS leases (
 task TEXT PRIMARY KEY, actor TEXT NOT NULL, instance TEXT NOT NULL,
 branch TEXT NOT NULL, worktree TEXT NOT NULL, baseline TEXT NOT NULL,
 paths TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS lease_expiry_idx ON leases(expires);
CREATE TABLE IF NOT EXISTS messages (
 id INTEGER PRIMARY KEY AUTOINCREMENT, sender TEXT NOT NULL, recipient TEXT NOT NULL,
 task TEXT NOT NULL, idem TEXT NOT NULL, fingerprint TEXT NOT NULL,
 packet TEXT NOT NULL, created INTEGER NOT NULL, acked INTEGER,
 UNIQUE(sender, idem)
);
CREATE INDEX IF NOT EXISTS inbox_idx ON messages(recipient, acked, id);
CREATE TABLE IF NOT EXISTS reviews (
 target INTEGER NOT NULL REFERENCES messages(id), reviewer TEXT NOT NULL,
 message INTEGER NOT NULL REFERENCES messages(id), position TEXT NOT NULL,
 PRIMARY KEY(target, reviewer)
);
"""


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True,
                          timeout=8).stdout.decode("utf-8", "strict").strip()


def ident(value, name):
    if not isinstance(value, str) or not IDENT.fullmatch(value):
        raise ValueError(f"Invalid {name}; use a short opaque ID")
    return value


def private_check(obj):
    if scan("coord-packet", compact(obj), private_words()):
        raise ValueError("Packet rejected by privacy scanner; use sanitized opaque references")


def paths_checked(paths, required=True):
    if required and not paths or len(paths) > 20:
        raise ValueError("Declare 1–20 exact repository-relative paths")
    out = []
    for value in paths:
        p = PurePosixPath(value)
        if (not value or len(value) > 180 or p.is_absolute() or str(p) != value
                or len(p.parts) == 0 or any(x in {".", "..", ".git"} for x in p.parts)
                or any(c in value for c in ("\\", "\n", "\r", "\x00", "*", "?", "[", "]", ":"))):
            raise ValueError("Invalid path; use an explicit repository-relative file or directory")
        if value not in out:
            out.append(value)
    private_check(out)
    return sorted(out)


def overlaps(left, right):
    return left == right or left.startswith(right + "/") or right.startswith(left + "/")


def covers(parent, child):
    return child == parent or child.startswith(parent + "/")


def scope_for_git():
    branch = git("symbolic-ref", "--short", "HEAD")
    if branch in {"main", "master"}:
        raise ValueError("Claim from a separate topic worktree/branch, not main")
    return branch, git("rev-parse", "--show-toplevel"), git("rev-parse", "HEAD")


def connection():
    common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir"))
    directory = common / "scs-coord-v1"
    if directory.is_symlink():
        raise ValueError("Coordination directory must not be a symlink")
    directory.mkdir(mode=0o700, exist_ok=True)
    db = directory / "mailbox.sqlite3"
    if db.is_symlink():
        raise ValueError("Coordination database must not be a symlink")
    old = os.umask(0o077)
    try:
        conn = sqlite3.connect(db, timeout=8, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        # SQLite does not wait its turn here when two sessions create the mailbox at the same moment.
        for attempt in range(40):
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                break
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc) or attempt == 39:
                    raise
                time.sleep(0.05)
        conn.executescript(SCHEMA)
    finally:
        os.umask(old)
    return conn


@contextmanager
def transaction(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()


def claim(conn, actor, instance, task, paths, ttl, scope, now=None):
    now = int(time.time()) if now is None else now
    ident(actor, "actor"); ident(instance, "instance"); ident(task, "task")
    if not 30 <= ttl <= 3600:
        raise ValueError("Lease TTL must be 30–3600 seconds")
    paths = paths_checked(paths)
    private_check([actor, instance, task, scope[0]])
    branch, worktree, baseline = scope
    with transaction(conn):
        for existing in conn.execute("SELECT * FROM leases WHERE expires>?", (now,)):
            existing_paths = json.loads(existing["paths"])
            same = (existing["actor"], existing["instance"], existing["task"], existing["worktree"]) == (actor, instance, task, worktree)
            if same:
                if paths == existing_paths and branch == existing["branch"]:
                    return {"task": task, "expires": existing["expires"], "duplicate": True}
                raise ValueError("Release the current claim before changing its path scope")
            if existing["task"] == task or any(overlaps(a, b) for a in paths for b in existing_paths):
                raise ValueError(f"Conflict with active task {existing['task']} held by {existing['actor']}")
        conn.execute("INSERT OR REPLACE INTO leases VALUES(?,?,?,?,?,?,?,?)",
                     (task, actor, instance, branch, worktree, baseline, compact(paths), now + ttl))
    return {"task": task, "baseline": baseline, "paths": paths, "expires": now + ttl}


def own_lease(conn, actor, instance, task, scope, now):
    row = conn.execute("SELECT * FROM leases WHERE task=?", (task,)).fetchone()
    if row is None or row["expires"] <= now or (row["actor"], row["instance"], row["branch"], row["worktree"]) != (actor, instance, scope[0], scope[1]):
        raise ValueError("No active claim for this actor, instance and worktree")
    return row


def change_lease(conn, actor, instance, task, scope, ttl=None, now=None):
    now = int(time.time()) if now is None else now
    with transaction(conn):
        own_lease(conn, actor, instance, task, scope, now)
        if ttl is None:
            conn.execute("DELETE FROM leases WHERE task=?", (task,))
            return {"task": task, "released": True}
        if not 30 <= ttl <= 3600:
            raise ValueError("Lease TTL must be 30–3600 seconds")
        conn.execute("UPDATE leases SET expires=? WHERE task=?", (now + ttl, task))
    return {"task": task, "expires": now + ttl}


def guard(conn, actor, instance, task, scope, now=None):
    now = int(time.time()) if now is None else now
    row = own_lease(conn, actor, instance, task, scope, now)
    names = set()
    for args in (("diff", "--no-renames", "--name-only", "-z", row["baseline"], "HEAD"),
                 ("diff", "--no-renames", "--name-only", "-z", "HEAD"),
                 ("ls-files", "--others", "--exclude-standard", "-z")):
        raw = subprocess.run(["git", *args], check=True, capture_output=True, timeout=8).stdout
        names.update(x.decode("utf-8", "strict") for x in raw.split(b"\0") if x)
    allowed = json.loads(row["paths"])
    unexpected = sorted(n for n in names if not any(covers(p, n) for p in allowed))
    private_check(unexpected)
    if unexpected:
        raise ValueError("Unclaimed changed paths: " + compact(unexpected[:20]))
    return {"task": task, "guard": "PASS", "changed": len(names)}


def text_field(value, limit, required=False):
    if not isinstance(value, str) or (required and not value.strip()) or len(value) > limit or any(ord(c) < 32 for c in value):
        raise ValueError(f"Expected short single-line text (max {limit} characters)")
    return value


def send(conn, actor, recipient, task, key, kind, summary, next_action, evidence, paths, baseline,
         reply_to=None, position=None):
    ident(actor, "actor"); ident(recipient, "recipient"); ident(task, "task")
    if actor == recipient or not KEY.fullmatch(key) or kind not in KINDS:
        raise ValueError("Require another recipient, idempotency key and known kind")
    text_field(summary, 320, True); text_field(next_action, 160)
    if len(evidence) > 8 or any(not REF.fullmatch(x) or "://" in x or ".." in x for x in evidence):
        raise ValueError("Use up to eight sanitized relative/hash evidence references")
    if kind in {"RESULT", "BLOCKER", "REVIEW_REQUEST", "REVIEW"} and (not evidence or not next_action.strip()):
        raise ValueError("Result, blocker and review packets require evidence and a next action")
    if not re.fullmatch(r"[0-9a-f]{40}", baseline):
        raise ValueError("Use the full Git baseline commit SHA")
    if (kind == "REVIEW") != (position in POSITIONS and reply_to is not None):
        raise ValueError("A review must specify a position and an exact message ID")
    if kind != "REVIEW" and (position is not None or reply_to is not None):
        raise ValueError("Review position and reply target are only allowed for REVIEW")
    packet = {"v":1,"from":actor,"to":recipient,"task":task,"kind":kind,"summary":summary,
              "next":next_action,"evidence":evidence,"paths":paths_checked(paths, False),"baseline":baseline}
    if kind == "REVIEW":
        packet.update({"reply_to":reply_to,"position":position})
    private_check(packet); private_check(key)
    fingerprint = hashlib.sha256(compact(packet).encode()).hexdigest()
    now = int(time.time())
    with transaction(conn):
        previous = conn.execute("SELECT id,fingerprint FROM messages WHERE sender=? AND idem=?", (actor,key)).fetchone()
        if previous:
            if previous["fingerprint"] != fingerprint:
                raise ValueError("Idempotency key reused with changed content")
            return {"id":previous["id"],"duplicate":True}
        if kind == "REVIEW":
            target = conn.execute("SELECT * FROM messages WHERE id=?", (reply_to,)).fetchone()
            if target is None:
                raise ValueError("Review target does not exist")
            original = json.loads(target["packet"])
            if (original["kind"] not in {"RESULT", "REVIEW_REQUEST"} or original["task"] != task
                    or original["from"] != recipient or original["to"] != actor or original["baseline"] != baseline):
                raise ValueError("Review must be independent and match task, peer, target and baseline")
            if conn.execute("SELECT 1 FROM reviews WHERE target=? AND reviewer=?", (reply_to, actor)).fetchone():
                raise ValueError("Review already recorded; a changed result needs a new target")
        cur = conn.execute("INSERT INTO messages(sender,recipient,task,idem,fingerprint,packet,created) VALUES(?,?,?,?,?,?,?)",
                           (actor,recipient,task,key,fingerprint,compact(packet),now))
        mid = cur.lastrowid
        if kind == "REVIEW":
            conn.execute("INSERT INTO reviews VALUES(?,?,?,?)", (reply_to,actor,mid,position))
    return {"id":mid,"duplicate":False}


def inbox(conn, actor, limit=1, wait=0):
    ident(actor, "actor")
    if not 1 <= limit <= 20 or not 0 <= wait <= 300:
        raise ValueError("Limit 1–20; wait 0–300 seconds")
    deadline = time.monotonic() + wait
    while True:
        rows = conn.execute("SELECT id,created,packet FROM messages WHERE recipient=? AND acked IS NULL ORDER BY id LIMIT ?",
                            (actor,limit)).fetchall()
        if rows or time.monotonic() >= deadline:
            return {"messages":[{"id":r["id"],"at":r["created"],**json.loads(r["packet"])} for r in rows]}
        time.sleep(min(0.2, max(0, deadline-time.monotonic())))


def ack(conn, actor, mid):
    with transaction(conn):
        row = conn.execute("SELECT recipient,acked FROM messages WHERE id=?", (mid,)).fetchone()
        if row is None or row["recipient"] != actor:
            raise ValueError("Only the recipient may acknowledge delivery")
        if row["acked"] is None:
            conn.execute("UPDATE messages SET acked=? WHERE id=?", (int(time.time()),mid))
    return {"id":mid,"acknowledged":True}


def triage(conn, actor, target):
    row = conn.execute("SELECT sender,recipient,packet FROM messages WHERE id=?", (target,)).fetchone()
    if row is None or actor not in {row["sender"],row["recipient"]}:
        raise ValueError("Unknown review target for actor")
    if json.loads(row["packet"])["kind"] not in {"RESULT", "REVIEW_REQUEST"}:
        raise ValueError("Not a reviewable result")
    reviews = conn.execute("SELECT position,message FROM reviews WHERE target=?", (target,)).fetchall()
    positions = {r["position"] for r in reviews}
    status = ("DISPUTED" if "CHALLENGE" in positions else "INCONCLUSIVE" if "UNCERTAIN" in positions
              else "AGREED_PENDING_VERIFICATION" if positions else "PENDING_INDEPENDENT_REVIEW")
    return {"target":target,"status":status,"review_ids":[r["message"] for r in reviews],
            "authority":"advisory-only"}


def status(conn, actor, task=None, limit=10):
    now = int(time.time())
    active = conn.execute("SELECT COUNT(*) FROM leases WHERE expires>?", (now,)).fetchone()[0]
    if task is not None:
        ident(task, "task")
        rows = conn.execute("SELECT task,actor,branch,paths,expires FROM leases WHERE expires>? AND task=?", (now,task)).fetchall()
    else:
        rows = conn.execute("SELECT task,actor,branch,paths,expires FROM leases WHERE expires>? ORDER BY expires LIMIT ?", (now,limit)).fetchall()
    claims=[]
    for row in rows:
        paths=json.loads(row["paths"])
        claims.append({**dict(row),"paths":paths if task else paths[:3],"path_count":len(paths)})
    return {"actor":actor,"unread":conn.execute("SELECT COUNT(*) FROM messages WHERE recipient=? AND acked IS NULL",(actor,)).fetchone()[0],
            "active":active,"claims":claims}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--actor", required=True)
    p.add_argument("--session", help="Unique stable session ID for leases")
    sub = p.add_subparsers(dest="op", required=True)
    cl = sub.add_parser("claim"); cl.add_argument("task"); cl.add_argument("--path",action="append",required=True);cl.add_argument("--ttl",type=int,default=900)
    for name in ("renew","release","guard"):
        a = sub.add_parser(name);a.add_argument("task")
        if name=="renew": a.add_argument("--ttl",type=int,default=900)
    s = sub.add_parser("send")
    for name in ("to","task","key","kind","summary"):
        s.add_argument("--"+name,required=True)
    s.add_argument("--next",default="");s.add_argument("--evidence",action="append",default=[])
    s.add_argument("--path",action="append",default=[]);s.add_argument("--baseline")
    s.add_argument("--reply-to",type=int);s.add_argument("--position")
    a = sub.add_parser("inbox");a.add_argument("--limit",type=int,default=1);a.add_argument("--wait",type=float,default=0)
    a = sub.add_parser("ack");a.add_argument("id",type=int)
    a = sub.add_parser("triage");a.add_argument("id",type=int)
    a = sub.add_parser("status");a.add_argument("--task",help="Inspect one claim with its full path scope")
    args = p.parse_args(argv)
    conn = None
    try:
        actor = ident(args.actor,"actor"); private_check(actor)
        conn = connection()
        if args.op in {"claim","renew","release","guard"}:
            session = ident(args.session,"session");scope = scope_for_git()
            if args.op=="claim": result=claim(conn,actor,session,args.task,args.path,args.ttl,scope)
            elif args.op=="guard": result=guard(conn,actor,session,args.task,scope)
            else: result=change_lease(conn,actor,session,args.task,scope,args.ttl if args.op=="renew" else None)
        elif args.op=="send":
            result=send(conn,actor,args.to,args.task,args.key,args.kind,args.summary,args.next,args.evidence,args.path,
                        args.baseline or git("rev-parse","HEAD"),args.reply_to,args.position)
        elif args.op=="inbox": result=inbox(conn,actor,args.limit,args.wait)
        elif args.op=="ack": result=ack(conn,actor,args.id)
        elif args.op=="triage": result=triage(conn,actor,args.id)
        else: result=status(conn,actor,args.task)
        print(compact(result))
    except (ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        p.exit(2, f"coord: {exc}\n")
    finally:
        if conn is not None: conn.close()


if __name__=="__main__":
    main()
