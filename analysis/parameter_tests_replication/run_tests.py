"""Run the parameter-test replication against the TikTok Research API.

Every test is one ordinary collection run of the study pipeline
(run_collection.py) with a fixed, fully specified configuration and its own
output folder under runs/<test_id>/. Nothing here edits the project's .env:
each test's settings are placed in the child process's environment, which
takes precedence over .env (src/config.py loads .env with override=False).
Only the API credentials and endpoints are still read from .env.

Usage (from the project root or from this folder):
    python analysis/parameter_tests_replication/run_tests.py            # all tests
    python analysis/parameter_tests_replication/run_tests.py H1 H2      # selected tests
    python analysis/parameter_tests_replication/run_tests.py --list     # show the plan
    python analysis/parameter_tests_replication/run_tests.py --dry-run  # validate configs only

A test whose runs/<test_id>/data/raw_posts.csv already exists is skipped, so
an interrupted session can simply be re-launched. Delete that folder to re-run
a test from scratch.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[1]
RUNS_DIR = HERE / "runs"

# ---------------------------------------------------------------------------
# Settings shared by every test. Anything not listed here (credentials,
# endpoints, retry/delay behaviour) comes from the project's .env.
# ---------------------------------------------------------------------------
BASE = {
    "TIKTOK_CLIENT": "research_api",
    "STUDY_START_DATE": "2026-03-01",
    "STUDY_END_DATE": "2026-09-20",
    "STUDY_KEYWORDS": "",
    "STUDY_RANDOM_ORDER": "true",          # random sample, not newest-first
    "STUDY_MAX_POSTS": "50",
    "SEARCH_OVERFETCH_FACTOR": "25",
    "STUDY_MAX_COMMENTS_PER_POST": "0",    # post metadata only
    "STUDY_MIN_COMMENTS": "0",
    "STUDY_MAX_VIDEO_DURATION_SECONDS": "30",
    "STUDY_REQUIRE_AI_LABEL": "false",     # NO forced-AI seed: labels are measured, never filtered on
    "STUDY_REQUIRE_REGIONS": "",
    "STUDY_EXCLUDE_REGIONS": "",
    "STUDY_REQUIRE_HASHTAG_CONTAINS": "",
    "STUDY_SORT_BY": "none",
    "STUDY_BOOST_HASHTAGS": "",
    "STUDY_MAX_POSTS_PER_ACCOUNT": "1",
    "STUDY_MIN_POSTS_PER_HASHTAG": "0",
    "STUDY_MAX_POSTS_PER_HASHTAG": "0",
    "STUDY_LANGUAGE": "en,fa,he,ar",
    "STUDY_LANGUAGE_MODE": "off",
    "SERVER_TRANSFER_MODE": "none",
    "LOG_LEVEL": "INFO",
}

# The seven war hashtags of the study plus the two snowball-discovered tags.
WAR_TAGS = ["iranwar", "usairanwar", "usavsiran", "iranuswar",
            "iranvsusa", "iranisraelwar", "iran\U0001F1EE\U0001F1F7"]
SNOWBALL_TAGS = ["standwithiran", "freeiran"]
ALL_TAGS = WAR_TAGS + SNOWBALL_TAGS

# Folder-safe labels for each hashtag (the flag emoji cannot go in a path).
TAG_LABEL = {t: t for t in ALL_TAGS}
TAG_LABEL["iran\U0001F1EE\U0001F1F7"] = "iran_flag"

# ---------------------------------------------------------------------------
# Test plan. H = per-hashtag profile (claims 1 and 3), L = language filter
# (claim 2). H1 (#iranwar) is the snowball seed (wave 0) and replaces the
# original forced-AI-label seed run.
# ---------------------------------------------------------------------------
TESTS: dict[str, dict] = {}
for i, tag in enumerate(ALL_TAGS, start=1):
    TESTS[f"H{i}_{TAG_LABEL[tag]}"] = {
        "purpose": ("Snowball seed (wave 0); per-hashtag profile" if i == 1
                    else "Per-hashtag profile"),
        "env": {"STUDY_HASHTAGS": tag},
    }

LANG_COMMON = {
    "STUDY_HASHTAGS": ",".join(ALL_TAGS),
    "STUDY_MIN_COMMENTS": "10",
    "STUDY_MIN_POSTS_PER_HASHTAG": "20",
}
TESTS["L1_language_off"] = {
    "purpose": "Language filter OFF (all 9 tags combined)",
    "env": {**LANG_COMMON, "STUDY_LANGUAGE_MODE": "off"},
}
TESTS["L2_language_detect"] = {
    "purpose": "Language filter DETECT en/fa/he/ar (all 9 tags combined)",
    "env": {**LANG_COMMON, "STUDY_LANGUAGE_MODE": "detect"},
}


def resolve(test_id: str) -> str:
    """Accept a full test id or just its prefix (e.g. 'H3')."""
    if test_id in TESTS:
        return test_id
    matches = [t for t in TESTS if t.split("_")[0] == test_id]
    if len(matches) != 1:
        raise SystemExit(f"Unknown test '{test_id}'. Use --list to see the plan.")
    return matches[0]


def child(test_id: str, dry_run: bool) -> int:
    """Run one test in THIS process (called via a subprocess per test)."""
    env = {**BASE, **TESTS[test_id]["env"]}
    out = RUNS_DIR / test_id
    env["OUTPUT_ROOT"] = str(out)
    os.environ.update(env)          # in-process: empty strings stay set
    sys.path.insert(0, str(PROJECT_ROOT))
    os.chdir(PROJECT_ROOT)          # so .env is found for the credentials
    import run_collection  # noqa: E402
    sys.argv = ["run_collection.py"] + (["--dry-run"] if dry_run else [])
    return run_collection.main()


def main(argv: list[str]) -> int:
    if argv[:1] == ["--child"]:
        return child(argv[1], dry_run="--dry-run" in argv)

    if "--list" in argv:
        for tid, spec in TESTS.items():
            print(f"{tid:24s} {spec['purpose']}\n{'':24s} {spec['env']}")
        return 0

    dry_run = "--dry-run" in argv
    selected = [resolve(a) for a in argv if not a.startswith("--")] or list(TESTS)

    failures = 0
    for tid in selected:
        if not dry_run and (RUNS_DIR / tid / "data" / "raw_posts.csv").exists():
            print(f"[skip] {tid}: already collected")
            continue
        print(f"[run ] {tid}: {TESTS[tid]['purpose']}", flush=True)
        rc = subprocess.call(
            [sys.executable, str(Path(__file__).resolve()), "--child", tid]
            + (["--dry-run"] if dry_run else []),
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        print(f"[done] {tid}: exit code {rc}", flush=True)
        failures += rc != 0
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
