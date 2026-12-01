#!/usr/bin/env python3
"""Second pass for accounts that collect_accounts.py could not find.

The usernames in a posts file are the ones recorded when the posts were
collected. An account that has since changed its username makes the user-info
lookup fail with "cannot find the user" even though it still exists. For each
`not_found` account this looks up that account's videos by video id (one
request per post, using a one-day window around the post's create_time). If a
video still exists, the API returns its author's CURRENT username, which is then
looked up again. Results update <name>_accounts.csv in place (adding a
`current_username` column) and rebuild <name>_with_accounts.csv.

Usage:
    python recover_accounts.py ../analysis_posts.csv
"""
from __future__ import annotations

import csv
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import src.config  # noqa: E402
from src.clients import build_client  # noqa: E402
from src.clients.research_client import TikTokClientError  # noqa: E402
from src.logging_setup import setup_logging  # noqa: E402
from collect_accounts import FIELDS, USER_INFO_URL  # noqa: E402

import logging  # noqa: E402
logger = logging.getLogger("recover_accounts")


def main() -> int:
    src_path = Path(sys.argv[1]).resolve()
    accounts_path = src_path.with_name(src_path.stem + "_accounts.csv")
    merged_path = src_path.with_name(src_path.stem + "_with_accounts.csv")

    with open(src_path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        post_columns = reader.fieldnames
        posts = list(reader)
    with open(accounts_path, encoding="utf-8", newline="") as f:
        accounts = list(csv.DictReader(f))

    settings = src.config.load_settings()
    setup_logging(logs_dir=settings.logs_dir, level=settings.log_level)
    client = build_client(settings)

    for acc in accounts:
        acc.setdefault("current_username", "")
        if acc["status"] != "not_found":
            continue
        user = acc["username"]
        found_names, videos_seen = set(), 0
        for p in (p for p in posts if p["username"].strip().lstrip("@") == user):
            day = date.fromisoformat(p["create_time"][:10])
            body = {
                "query": {"and": [{"operation": "EQ", "field_name": "video_id",
                                   "field_values": [p["post_id"]]}]},
                "start_date": (day - timedelta(days=1)).strftime("%Y%m%d"),
                "end_date": (day + timedelta(days=1)).strftime("%Y%m%d"),
                "max_count": 10,
            }
            try:
                data = client._request(settings.video_query_url,
                                       params={"fields": "id,username"}, body=body)
            except TikTokClientError as exc:
                logger.warning("Video %s lookup failed: %s", p["post_id"], exc)
                continue
            for v in data.get("videos", []):
                videos_seen += 1
                if v.get("username"):
                    found_names.add(v["username"])

        new_names = found_names - {user}
        if not videos_seen:
            acc["status"] = "not_found (videos also gone: account deleted, banned or private)"
        elif not new_names:
            acc["status"] = "not_found (videos still listed under same username; profile not public)"
        else:
            new = sorted(new_names)[0]
            acc["current_username"] = new
            try:
                data = client._request(USER_INFO_URL, params={"fields": ",".join(FIELDS)},
                                       body={"username": new})
                acc["status"] = "ok (renamed)"
                for field in FIELDS:
                    value = data.get(field, "")
                    acc[field] = int(value) if isinstance(value, bool) else value
            except TikTokClientError as exc:
                acc["status"] = f"renamed to {new}, but lookup failed: {str(exc)[:150]}"
        logger.info("@%s -> %s", user, acc["status"])

    columns = ["username", "current_username", "status"] + FIELDS + ["collected_at"]
    with open(accounts_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(accounts)

    by_user = {a["username"]: a for a in accounts}
    extra = ["account_status", "account_current_username"] + \
        [f"account_{c}" for c in FIELDS] + ["account_collected_at"]
    with open(merged_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=post_columns + extra)
        w.writeheader()
        for p in posts:
            acc = by_user.get(p["username"].strip().lstrip("@"), {})
            out = dict(p)
            out["account_status"] = acc.get("status", "not collected")
            out["account_current_username"] = acc.get("current_username", "")
            for c in FIELDS:
                out[f"account_{c}"] = acc.get(c, "")
            out["account_collected_at"] = acc.get("collected_at", "")
            w.writerow(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
