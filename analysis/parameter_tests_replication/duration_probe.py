"""Duration probe: what share of each final hashtag's videos is longer than 180 s?

The main collection excluded videos over STUDY_MAX_VIDEO_DURATION_SECONDS=180,
but those exclusions were only logged at DEBUG level, so the run logs do not
record how many there were. This probe draws a random sample of each of the
eight final search hashtags over the study window with NO filters applied and
tabulates video_duration.

Usage:
    python analysis/parameter_tests_replication/duration_probe.py
Writes results/duration_probe.csv (one row per sampled post) and prints a summary.
"""
from __future__ import annotations

import csv
import io
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(HERE))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="backslashreplace")

from run_tests import BASE  # noqa: E402

FINAL_TAGS = ["standwithiran", "iranwar", "usairanwar", "usavsiran", "iranuswar",
              "iranvsusa", "iranisraelwar", "iran\U0001F1EE\U0001F1F7"]
PER_TAG = 300
CAP = 180


def main() -> None:
    os.environ.update(BASE)
    os.chdir(PROJECT_ROOT)
    import src.config
    from src.clients import build_client
    from src.logging_setup import setup_logging

    settings = src.config.load_settings()
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    setup_logging(logs_dir=out, level="WARNING")
    client = build_client(settings)

    rows, summary = [], []
    for tag in FINAL_TAGS:
        durs = []
        for post in client.search_posts(hashtags=[tag], start_date=settings.start_date,
                                        end_date=settings.end_date, language="",
                                        max_posts=PER_TAG, random_order=True):
            durs.append(post.video_duration)
            rows.append({"hashtag": tag, "post_id": post.post_id,
                         "video_duration": post.video_duration})
        known = [d for d in durs if d > 0]
        over = sum(d > CAP for d in known)
        summary.append((tag, len(durs), len(known), over))
        print(f"#{tag}: {len(durs)} sampled, {len(known)} with a duration, "
              f"{over} over {CAP}s ({over / len(known) * 100 if known else 0:.1f}%)", flush=True)

    with open(out / "duration_probe.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["hashtag", "post_id", "video_duration"])
        w.writeheader()
        w.writerows(rows)
    n = sum(s[2] for s in summary)
    o = sum(s[3] for s in summary)
    print(f"TOTAL: {o} of {n} videos with a known duration exceed {CAP}s "
          f"({o / n * 100:.1f}%); requests used: {getattr(client, '_requests_made', '?')}")


if __name__ == "__main__":
    main()
