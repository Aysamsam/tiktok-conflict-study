# Parameter tests - replication results

## Claim 1 - The AI-label rate differs by hashtag

Each hashtag was searched on its own with identical settings (see README). `has_ai_label` was measured, never used as a filter.

| Hashtag | Group | n | AI-labelled | Rate | 95% CI (Wilson) | Platform-detected | Creator-disclosed |
|---|---|---|---|---|---|---|---|
| #freeiran | snowball | 50 | 14 | 28% | 17%-42% | 12 | 2 |
| #usavsiran | war | 50 | 10 | 20% | 11%-33% | 7 | 3 |
| #iranvsusa | war | 50 | 10 | 20% | 11%-33% | 8 | 2 |
| #standwithiran | snowball | 50 | 8 | 16% | 8%-29% | 7 | 1 |
| #usairanwar | war | 50 | 7 | 14% | 7%-26% | 6 | 1 |
| #iran🇮🇷 | war | 50 | 7 | 14% | 7%-26% | 5 | 2 |
| #iranuswar | war | 50 | 6 | 12% | 6%-24% | 6 | 0 |
| #iranisraelwar | war | 50 | 2 | 4% | 1%-13% | 1 | 1 |
| #iranwar | war | 50 | 1 | 2% | 0%-10% | 0 | 1 |

- Range: 2% (#iranwar) to 28% (#freeiran).
- Pearson chi-square test of independence (hashtag x AI label): chi2(8) = 20.97, p = 0.007, Cramer's V = 0.22.
- Sensitivity, 0 post(s) sampled by more than one tag counted once: chi2(8) = 20.97, p = 0.007, V = 0.22.
- Snowball tags pooled 22% (22/100) vs war tags pooled 12% (43/350): z = 2.44, p = 0.015.

## Claim 3a - The hashtags return conflict-relevant content

A post counts as relevant when its caption or other hashtags, **with the searched hashtag removed**, name a conflict party (Iran, Israel, Tehran, IRGC, IDF, Khamenei, Netanyahu, Hezbollah, Houthi...) or use war vocabulary (war, missile, strike, drone, nuclear, ceasefire...). Dictionaries are defined in `analyze.py`; `relevance_coding_sheet.csv` gives a random sample for checking by hand.

| Hashtag | Names a conflict party | War vocabulary | Either (relevant) |
|---|---|---|---|
| #iranwar | 72% | 52% | 84% |
| #usairanwar | 70% | 44% | 78% |
| #usavsiran | 62% | 44% | 72% |
| #iranuswar | 82% | 60% | 86% |
| #iranvsusa | 70% | 64% | 86% |
| #iranisraelwar | 66% | 42% | 68% |
| #iran🇮🇷 | 32% | 10% | 34% |
| #standwithiran | 40% | 4% | 44% |
| #freeiran | 84% | 6% | 86% |

## Claim 3b - #standwithiran and #freeiran are popular and found by snowballing

Snowball from the single seed **#iranwar** (no forced AI label). A study tag joins the next wave when it appears on at least two posts of a sample already reached.

- Wave 0: #iranwar
- Wave 1: #freeiran
- Wave 2: #standwithiran
- Wave 3: #iran🇮🇷
- Not reached: #usairanwar, #usavsiran, #iranuswar, #iranvsusa, #iranisraelwar

Top topical hashtags co-occurring with #iranwar (n = 50; platform tags such as #fyp removed; full list in `seed_cooccurring_tags.csv`):

| Rank | Hashtag | Posts | Share of seed sample |
|---|---|---|---|
| 1 | #iran | 10 | 20% |
| 2 | #trump | 5 | 10% |
| 3 | #breakingnews | 3 | 6% |
| 4 | #israel | 3 | 6% |
| 5 | #middleeast | 3 | 6% |
| 6 | #straitofhormuz | 3 | 6% |
| 7 | #creatorsearchinsights | 2 | 4% |
| 8 | #freeiran | 2 | 4% |
| 9 | #geopolitics | 2 | 4% |
| 10 | #iranisrael | 2 | 4% |
| 11 | #islamabad | 2 | 4% |
| 12 | #middleeastconflict | 2 | 4% |
| 13 | #politics | 2 | 4% |
| 14 | #tehran | 2 | 4% |
| 15 | #warzone | 2 | 4% |

How often each study tag turns up in the other eight tags' samples:

| Hashtag | Group | Samples it appears in | Share of their posts | Rank among #iranwar co-tags |
|---|---|---|---|---|
| #iranwar | war | 5/8 | 4% | not present |
| #iran🇮🇷 | war | 7/8 | 4% | not present |
| #standwithiran | snowball | 2/8 | 4% | not present |
| #freeiran | snowball | 4/8 | 3% | #8 |
| #iranisraelwar | war | 2/8 | 2% | not present |
| #usairanwar | war | 0/8 | 0% | not present |
| #usavsiran | war | 1/8 | 0% | not present |
| #iranuswar | war | 1/8 | 0% | not present |
| #iranvsusa | war | 1/8 | 0% | not present |

Volume (popularity) - posts per hashtag in the study window, unfiltered, counted by `volume_probe.py` up to a cap of 2,100 per tag ("2,100+" = cap reached), with the median engagement of the H-test sample:

| Hashtag | Group | Posts in window | Median views | Median likes |
|---|---|---|---|---|
| #iranwar | war | 2,100+ | 452.0 | 19.0 |
| #iranvsusa | war | 2,100+ | 646.0 | 20.0 |
| #iran🇮🇷 | war | 2,100+ | 514.0 | 64.5 |
| #standwithiran | snowball | 2,100+ | 288.5 | 61.5 |
| #freeiran | snowball | 2,100+ | 728.5 | 43.5 |
| #iranisraelwar | war | 2,013 | 318.5 | 26.5 |
| #iranuswar | war | 1,978 | 472.0 | 17.5 |
| #usavsiran | war | 1,572 | 590.0 | 13.5 |
| #usairanwar | war | 1,106 | 269.5 | 14.0 |

## Claim 2 - Enforcing the language filter changes the data little

**(a) Two live runs**, same nine tags and settings, only `STUDY_LANGUAGE_MODE` differs (off vs detect en/fa/he/ar):

|  | Filter off | Filter detect |
|---|---|---|
| Posts | 50 | 50 |
| AI-label rate | 14% | 8% |
| Conflict-relevant | 38% | 44% |
| Median views | 529.5 | 1124.0 |
| Top regions | PK 29, US 5, SA 3, BD 2 | PK 25, US 8, GB 5, VN 2 |

- AI-label rate difference: z = 0.96, p = 0.338.
- Region distribution: total variation distance = 0.30 (0 = identical, 1 = no overlap).
- Study-tag mix: total variation distance = 0.14.
- Detect run's own filter log: 502 captions checked, 124 rejected (25%), 184 too short to classify and kept.

**(b) Paired check** - the project's own language filter (langdetect, seeded) applied offline to all 496 unique posts collected with the filter off:

|  | Before filter | After filter |
|---|---|---|
| Posts | 496 | 357 |
| AI-label rate | 15% | 18% |
| Conflict-relevant | 66% | 66% |
| Median views | 469.5 | 453 |

- Posts removed by the filter: 139 (28%); 187 captions were too short to classify and were kept.
- Region distribution shift: TVD = 0.12; study-tag mix shift: TVD = 0.07.

![AI-label rate by hashtag](ai_rate_by_hashtag.png)

