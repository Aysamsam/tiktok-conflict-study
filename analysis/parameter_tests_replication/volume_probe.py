"""Volume probe: how many posts does each hashtag have in the study window?

This is the popularity measure for claim 3b. For each study hashtag it pages
through the Research API search (newest-first in each 30-day window, no
eligibility filters at all) and counts the posts returned, up to CAP posts per
hashtag spread evenly across the windows. A tag that reaches the cap has at
least CAP posts; the probe cannot tell how many more. Uses about
CAP/100 + 7 requests per hashtag.

Usage:
    python analysis/parameter_tests_replication/volume_probe.py
Writes results/volume_probe.csv. Re-running overwrites it.
"""
from __future__ import annotations

import csv
import io
import os
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(HERE))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="backslashreplace")

from run_tests import ALL_TAGS, BASE  # noqa: E402

CAP = 2100  # 300 per 30-day window across the 7 windows of the study period


def main() -> None:
    os.environ.update(BASE)
    os.chdir(PROJECT_ROOT)
    import src.config
    from src.clients import build_client
    from src.logging_setup import setup_logging

    settings = src.config.load_settings()
    (HERE / "results").mkdir(exist_ok=True)
    setup_logging(logs_dir=HERE / "results", level="INFO")
    client = build_client(settings)

    rows = []
    for tag in ALL_TAGS:
        before = getattr(client, "_requests_made", 0)
        months = Counter()
        n = 0
        for post in client.search_posts(hashtags=[tag], start_date=settings.start_date,
                                        end_date=settings.end_date, language="",
                                        max_posts=CAP, random_order=False):
            n += 1
            months[str(post.create_time)[:7]] += 1
        used = getattr(client, "_requests_made", 0) - before
        rows.append({"hashtag": tag, "posts_counted": n, "reached_cap": n >= CAP,
                     "requests_used": used,
                     "by_month": "; ".join(f"{m}:{c}" for m, c in sorted(months.items()))})
        print(f"#{tag}: {n}{'+' if n >= CAP else ''} posts ({used} requests)", flush=True)

    with open(HERE / "results" / "volume_probe.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
