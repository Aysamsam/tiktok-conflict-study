# Parameter tests: replication protocol

This folder re-runs the hashtag parameter tests behind three thesis claims in
a form anyone with Research API access can repeat. It replaces the earlier
exploratory experiments, which are no longer part of this repository.

The main change from those logs is that **there is no seed run with a forced
AI label**. The original run 1 kept only AI-labelled posts
(`STUDY_REQUIRE_AI_LABEL=true`), so it could not say how common AI content
is. In this replication, the AI label is always *measured* and never used as
a filter. The snowball starts from a natural search of the single hashtag
**#iranwar**.

## Claims and the tests behind them

| # | Thesis claim | Test | Evidence |
|---|---|---|---|
| 1 | The share of AI-labelled content differs by hashtag | H1–H9: each hashtag searched alone, identical settings | AI-label rate per tag with 95% Wilson CIs; chi-square test of hashtag × AI label |
| 2 | Enforcing the language filter does not change the data much | L1 vs L2: same 9 tags, language filter `off` vs `detect`; plus a paired check that re-runs the same detector offline on every post collected with the filter off | AI-label rate, relevance, engagement, region and hashtag mix, with and without the filter |
| 3a | The seven war hashtags return content relevant to the war | H1–H7 | Share of posts that name a conflict party or use war vocabulary *after the searched tag is removed* |
| 3b | #standwithiran and #freeiran are popular and were found by snowballing | Snowball from H1 (#iranwar), then H8–H9; volume probe | Wave-by-wave snowball; rank of each tag among #iranwar's co-occurring hashtags; how often each tag turns up in the other tags' samples; unfiltered post count per tag |

Hashtags: the seven war tags `iranwar, usairanwar, usavsiran, iranuswar,
iranvsusa, iranisraelwar, iran🇮🇷`, plus the two snowball tags
`standwithiran, freeiran`.

## Fixed settings (all tests)

| Setting | Value | Why |
|---|---|---|
| Window | 2026-03-01 to 2026-09-20 | Same window as the main dataset |
| Order | Random sample (`STUDY_RANDOM_ORDER=true`) | Avoids clustering in one time slice |
| Sample size | 50 posts per test | As in the original tests |
| `STUDY_REQUIRE_AI_LABEL` | false | The AI label is measured, never filtered on (no seed) |
| Max video duration | 30 s | Carried over from the original tests |
| Max posts per account | 1 | Stops one prolific account dominating a tag |
| Min comments | 0 (H tests) / 10 (L tests) | L tests repeat the original language test's settings |
| Language | `off` for H tests; L tests compare `off` with `detect` for en, fa, he, ar | Languages match the main dataset |
| Region filters, rank boost, hashtag caps | none | Keeps the tests about the hashtags themselves |
| Comments | not collected | Only post metadata is needed |

The full per-test configuration is in `run_tests.py` (`BASE` and `TESTS`).
Each run's log in `runs/<test>/logs/` begins with the exact resolved
configuration it used.

## How to reproduce

```bash
# from the project root, with Research API credentials in .env
python analysis/parameter_tests_replication/run_tests.py --list     # show the plan
python analysis/parameter_tests_replication/run_tests.py            # collect (~11 runs, a few minutes)
python analysis/parameter_tests_replication/volume_probe.py         # post counts per tag (~360 requests)
python analysis/parameter_tests_replication/analyze.py              # write results/
```

Runs that are already collected are skipped. Delete `runs/<test>/` to repeat a
single test. The analysis needs only the standard library, matplotlib, and the
project's own language filter.

### Two levels of reproducibility

**1. Re-analysing the collected data gives identical results.** The posts
collected for this thesis (November 2026) are saved in `runs/`. Running
`analyze.py` on them reproduces every number in `results/RESULTS.md`
exactly. The analysis has no randomness left in it: the language detector is
seeded, the hand-check sample uses a fixed seed (42), and tied rankings break
alphabetically. Share the `runs/` folder with the scripts to give someone this
level.

**2. Re-collecting from the API gives similar, not identical, results.**
`run_tests.py` asks TikTok for a random sample (`is_random`), and the API
takes no seed, so each run draws different posts. Since this collection,
posts and accounts are also deleted, labels get added, and engagement counts
grow. A re-collection should reproduce the pattern, not the exact
percentages:

- AI-label rates differ clearly between hashtags. Expect a significant
  chi-square result, low rates for #iranwar / #iranisraelwar, and higher ones
  for #freeiran.
- The language filter removes a large share of posts but barely changes the
  AI-label rate or the share of posts about the conflict.
- Most war hashtags are mostly on-topic, and #iran🇮🇷 / #standwithiran are
  much less so.
- #freeiran and #standwithiran are reached within the first couple of
  snowball waves from #iranwar.

With n = 50 per tag the 95% intervals are about ±10–13 points, so individual
rates can move that much between collections. To re-collect, move or delete
`runs/` first: `run_tests.py` skips any test that already has data.

## Outputs (`results/`)

| File | Contents |
|---|---|
| `RESULTS.md` | All tables and test statistics, ready to adapt for the thesis |
| `per_hashtag.csv` | Claims 1 and 3a: n, AI-label counts/rate/CI, label kind, relevance, engagement per tag |
| `ai_rate_by_hashtag.png` | Figure for claim 1 |
| `cooccurrence.csv` | Claim 3b: share of each tag's sample that carries each study tag |
| `seed_cooccurring_tags.csv` | Claim 3b: every hashtag co-occurring with #iranwar, ranked |
| `duration_probe.csv` | Length of a random sample of videos per final search tag, for the 180 s cut-off (made by `duration_probe.py`) |
| `volume_probe.csv` / `volume_probe.log` | Claim 3b: unfiltered post count per tag in the window (cap 2,100) |
| `language_comparison.csv` | Claim 2: live off/detect runs and the paired before/after check |
| `relevance_coding_sheet.csv` | 10 random posts per tag with the automatic relevance code, for checking by hand |

## Method notes

- **AI label.** `has_ai_label = 1` when TikTok shows either a creator-disclosed
  or a platform-detected AI label (see the project README, section 3). It is a
  lower bound on AI content, since unlabelled AI content is not counted.
- **Relevance coding** uses keywords and is defined in `analyze.py`
  (`ACTOR_TERMS`, `WAR_TERMS`). The searched hashtag is removed before coding,
  so a tag cannot make its own posts relevant. Spot-check it with
  `relevance_coding_sheet.csv` and report the agreement rate.
- **Independence.** A post carrying two study tags can be sampled by both
  tags' runs. `RESULTS.md` repeats the chi-square test with such duplicates
  counted once.
- **Snowball rule.** A study tag joins the next wave when it appears on at
  least two posts of a sample already reached, starting from #iranwar.
