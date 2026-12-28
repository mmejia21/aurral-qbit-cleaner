#!/usr/bin/env python3
"""Lightweight, zero-dependency queue janitor for Aurral + qBittorrent.

1. Promotes well-seeded queuedDL torrents in the target category to top priority
   so fast albums finish first.
2. Prunes dead torrents (0 seeds, low progress, stuck in metaDL/stalledDL beyond
   STALE_MINUTES) so Aurral can fail those tracks over to secondary sources.
"""

from __future__ import annotations

import http.cookiejar
import json
import os
import sqlite3
import sys
import time
import urllib.parse
import urllib.request

QBIT_URL = os.getenv("QBIT_URL", "http://127.0.0.1:8080").rstrip("/")
QBIT_CATEGORY = os.getenv("QBIT_CATEGORY", "aurral")
QBIT_USERNAME = os.getenv("QBIT_USERNAME", "")
QBIT_PASSWORD = os.getenv("QBIT_PASSWORD", "")
AURRAL_DB = os.getenv("AURRAL_DB", "")
STALE_SECONDS = float(os.getenv("STALE_MINUTES", "20")) * 60.0
MAX_DEAD_PROGRESS = float(os.getenv("MAX_DEAD_PROGRESS", "0.05"))
MIN_SEEDS_PROMOTE = int(os.getenv("MIN_SEEDS_PROMOTE", "2"))
DRY_RUN = os.getenv("DRY_RUN", "false").strip().lower() in ("1", "true", "yes")
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "10"))


def get_cookie_from_aurral_db(db_path: str) -> str:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT value FROM settings WHERE key = 'qbittorrentSession'"
        ).fetchone()
    finally:
        con.close()
    if not row or not row[0]:
        return ""
    return json.loads(row[0]).get("cookie", "")


def login_qbit(username: str, password: str) -> str:
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    body = urllib.parse.urlencode(
        {"username": username, "password": password}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{QBIT_URL}/api/v2/auth/login",
        data=body,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    resp = opener.open(req, timeout=HTTP_TIMEOUT).read().decode("utf-8", errors="ignore")
    if resp.strip() != "Ok.":
        raise RuntimeError(f"qBittorrent login failed: {resp.strip()}")
    return "; ".join(f"{c.name}={c.value}" for c in jar)


def get_auth_cookie() -> str:
    if QBIT_USERNAME:
        return login_qbit(QBIT_USERNAME, QBIT_PASSWORD)
    if AURRAL_DB:
        return get_cookie_from_aurral_db(AURRAL_DB)
    return ""


def qbit_get(path: str, cookie: str):
    headers = {"Cookie": cookie} if cookie else {}
    req = urllib.request.Request(f"{QBIT_URL}{path}", headers=headers)
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
        return json.loads(r.read())


def qbit_post(path: str, data: dict, cookie: str) -> None:
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    if cookie:
        headers["Cookie"] = cookie
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(
        f"{QBIT_URL}{path}", data=body, method="POST", headers=headers
    )
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
        r.read()


def main() -> int:
    cookie = get_auth_cookie()
    if not cookie and (QBIT_USERNAME or AURRAL_DB):
        print("Error: could not obtain a qBittorrent session cookie.", file=sys.stderr)
        return 1

    qs = urllib.parse.urlencode({"category": QBIT_CATEGORY})
    torrents = qbit_get(f"/api/v2/torrents/info?{qs}", cookie)
    now = time.time()

    dead_hashes: list[str] = []
    promote_hashes: list[str] = []

    for t in torrents:
        state = t.get("state", "")
        prog = float(t.get("progress") or 0.0)
        seeds = int(t.get("num_seeds") or 0)
        complete = int(t.get("num_complete") or 0)
        age = now - float(t.get("added_on") or now)

        if (
            state in ("metaDL", "stalledDL")
            and seeds == 0
            and prog < MAX_DEAD_PROGRESS
            and age > STALE_SECONDS
        ):
            dead_hashes.append(t["hash"])
        elif state == "queuedDL" and (
            complete >= MIN_SEEDS_PROMOTE or prog > MAX_DEAD_PROGRESS
        ):
            promote_hashes.append(t["hash"])

    if not DRY_RUN:
        if dead_hashes:
            qbit_post(
                "/api/v2/torrents/delete",
                {"hashes": "|".join(dead_hashes), "deleteFiles": "true"},
                cookie,
            )
        if promote_hashes:
            qbit_post(
                "/api/v2/torrents/topPrio",
                {"hashes": "|".join(promote_hashes)},
                cookie,
            )

    mode = " [DRY_RUN]" if DRY_RUN else ""
    print(
        f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] aurral-qbit-cleaner{mode}: "
        f"category={QBIT_CATEGORY}, total={len(torrents)}, "
        f"pruned_dead={len(dead_hashes)}, promoted_seeded={len(promote_hashes)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
