#!/usr/bin/env python3
"""Collect account (user) information for every author in a posts CSV.

For each unique `username` in the input file this queries the TikTok Research
API user-info endpoint (one request per account) and records the profile
fields below, as they are at collection time:

    display_name, bio_description, bio_url, avatar_url, is_verified,
    follower_count, following_count, likes_count, video_count

Usage:
    python collect_accounts.py ../analysis_posts.csv
    python collect_accounts.py ../analysis_posts.csv --limit 3      # quick test

Writes, next to the input file:
    <name>_accounts.csv              one row per account (resumable: accounts
                                     already present are skipped on re-run)
    <name>_with_accounts.csv         the input posts with the account columns
                                     appended (the input file is not modified)

Accounts that cannot be looked up (deleted, banned, private or renamed since
the post was collected) are kept with `status` set to the API's error text
and empty profile fields, so the gap is visible rather than silent.
Credentials and endpoints come from .env, as for run_collection.py.
"""
from __future__ import annotations

import argparse
import csv
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import src.config  # noqa: E402
from src.clients.research_client import ResearchApiClient, TikTokClientError  # noqa: E402
from src.clients import build_client  # noqa: E402
from src.logging_setup import setup_logging  # noqa: E402

USER_INFO_URL = "https://open.tiktokapis.com/v2/research/user/info/"
FIELDS = ["display_name", "bio_description", "bio_url", "avatar_url", "is_verified",
          "follower_count", "following_count", "likes_count", "video_count"]
OUT_COLUMNS = ["username", "status"] + FIELDS + ["collected_at"]

logger = logging.getLogger("collect_accounts")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("posts_csv", type=Path)
    parser.add_argument("--limit", type=int, default=0, help="Only look up this many new accounts.")
    args = parser.parse_args()

    src_path = args.posts_csv.resolve()
    accounts_path = src_path.with_name(src_path.stem + "_accounts.csv")
    merged_path = src_path.with_name(src_path.stem + "_with_accounts.csv")

    with open(src_path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        post_columns = reader.fieldnames
        posts = list(reader)
    usernames = list(dict.fromkeys(p["username"].strip().lstrip("@") for p in posts
                                   if p["username"].strip()))

    done = {}
    if accounts_path.exists():
        with open(accounts_path, encoding="utf-8", newline="") as f:
            done = {r["username"]: r for r in csv.DictReader(f)}
    todo = [u for u in usernames if u not in done]
    if args.limit:
        todo = todo[:args.limit]

    settings = src.config.load_settings()
    settings.ensure_directories()
    setup_logging(logs_dir=settings.logs_dir, level=settings.log_level)
    logger.info("%d unique accounts in %s; %d already collected; looking up %d now.",
                len(usernames), src_path.name, len(done), len(todo))
    client = build_client(settings)
    if not isinstance(client, ResearchApiClient):
        logger.error("TIKTOK_CLIENT must be research_api to look up accounts.")
        return 1

    new_file = not accounts_path.exists()
    with open(accounts_path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUT_COLUMNS)
        if new_file:
            writer.writeheader()
        for i, username in enumerate(todo, 1):
            row = {"username": username}
            try:
                data = client._request(USER_INFO_URL, params={"fields": ",".join(FIELDS)},
                                       body={"username": username})
                row["status"] = "ok"
                for field in FIELDS:
                    value = data.get(field, "")
                    row[field] = int(value) if isinstance(value, bool) else value
            except TikTokClientError as exc:
                # "cannot find the user": deleted, banned, renamed or not
                # publicly available since the post was collected.
                row["status"] = ("not_found" if "cannot find the user" in str(exc)
                                 else str(exc)[:300])
                if "quota" in str(exc).lower():
                    logger.error("%s", exc)
                    break
            row["collected_at"] = datetime.now(timezone.utc).isoformat()
            writer.writerow(row)
            f.flush()
            done[username] = row
            logger.info("[%d/%d] @%s: %s, followers=%s", i, len(todo), username,
                        row["status"][:60], row.get("follower_count", ""))

    # Merged copy: every post with its author's account fields appended.
    extra = ["account_status"] + [f"account_{c}" for c in FIELDS] + ["account_collected_at"]
    with open(merged_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=post_columns + extra)
        writer.writeheader()
        for p in posts:
            acc = done.get(p["username"].strip().lstrip("@"), {})
            out = dict(p)
            out["account_status"] = acc.get("status", "not collected")
            for c in FIELDS:
                out[f"account_{c}"] = acc.get(c, "")
            out["account_collected_at"] = acc.get("collected_at", "")
            writer.writerow(out)

    ok = sum(1 for u in usernames if done.get(u, {}).get("status") == "ok")
    logger.info("Accounts collected OK: %d of %d. Files: %s, %s",
                ok, len(usernames), accounts_path.name, merged_path.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
