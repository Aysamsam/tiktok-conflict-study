"""Analyse the parameter-test replication runs and write thesis-ready results.

Usage:
    python analysis/parameter_tests_replication/analyze.py

Reads runs/<test_id>/data/raw_posts.csv and runs/<test_id>/logs/*.log for
every test defined in run_tests.py and writes, under results/:

    per_hashtag.csv            Claim 1 + 3: AI-label rate, relevance, engagement per tag
    cooccurrence.csv           Claim 3: share of each tag's sample carrying each study tag
    seed_cooccurring_tags.csv  Claim 3: every hashtag co-occurring with the #iranwar seed
    language_comparison.csv    Claim 2: filter off vs detect, live runs + paired check
    relevance_coding_sheet.csv Hand-validation sample for the automatic relevance coding
    ai_rate_by_hashtag.png     Figure for claim 1
    RESULTS.md                 All tables and test statistics in one document

Only the standard library, matplotlib and the project's own language filter
are used, so the numbers can be reproduced without extra dependencies.
"""
from __future__ import annotations

import csv
import io
import math
import random
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(HERE))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="backslashreplace")

from run_tests import ALL_TAGS, SNOWBALL_TAGS, TAG_LABEL, TESTS, WAR_TAGS  # noqa: E402
from src.language import LanguageFilter  # noqa: E402

RUNS = HERE / "runs"
OUT = HERE / "results"
SEED = "iranwar"
LANGUAGES = ["en", "fa", "he", "ar"]

# ---------------------------------------------------------------------------
# Relevance coding. A post is coded "conflict-relevant" when its caption or
# hashtags - AFTER removing the hashtag it was searched by - name a party to
# the conflict or use war vocabulary. Removing the searched tag matters:
# otherwise every #iranwar post would trivially count as relevant.
# ---------------------------------------------------------------------------
# Captions in the samples are often Urdu, Persian, Arabic, Hebrew, Hindi/Nepali
# or Turkish, so each list carries those spellings alongside English. The US
# is a party to the conflict in this period (the #usairanwar / #usavsiran
# tags), so its leadership and named operations count as conflict actors.
ACTOR_TERMS = [
    # English / transliterated
    "iran", "israel", "tehran", "irgc", "khamenei", "khamnei", "khamnai",
    "khamanai", "netanyahu", "mossad", "hezbollah", "houthi", "persia", "lran",
    "trump", "hegseth", "pentagon", "hormuz", "epicfury", "epic fury",
    # Persian / Urdu / Arabic
    "ایران", "ايران", "اسرائیل", "اسرائيل", "تہران", "تهران", "طهران",
    "خامنه", "خامنئ", "نتانیاهو", "نتنياهو", "ہرمز", "هرمز",
    # Hebrew
    "איראן", "ישראל", "חמינאי", "טהרן",
    # Hindi / Nepali
    "ईरान", "इरान", "इजराइल", "इज़राइल", "इस्राइल",
    # Turkish
    "israil", "hürmüz", "tahran",
]
ACTOR_WORDS = {"idf", "zionist", "zionists", "ayatollah", "mullah", "mullahs"}
WAR_TERMS = [
    "missile", "airstrike", "bomb", "drone", "nuclear", "ceasefire",
    "soldier", "rocket", "explosion", "military", "attack", "invasion",
    "ww3", "worldwar", "warplane", "strike", "army", "weapon", "troop",
    # Persian / Urdu / Arabic
    "میزائل", "موشک", "صاروخ", "جنگ", "حرب", "حملہ", "حمله", "هجوم",
    # Hebrew
    "מלחמה", "טיל", "תקיפה",
    # Hindi / Nepali
    "मिसाइल", "युद्ध", "हमल", "लडाकु", "लड़ाकू",
    # Turkish
    "savaş", "füze", "saldırı",
]
WAR_WORDS = {"war", "wars"}
# Hashtags that say nothing about topic (reach-chasing platform tags).
GENERIC = re.compile(r"fyp|foryou|for_you|viral|trend|capcut|tiktok|explore|"
                     r"duet|reels?$|^fy$|^xyz|^blowthisup|^goviral")


def load_posts(test_id: str) -> list[dict]:
    path = RUNS / test_id / "data" / "raw_posts.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def tags_of(row: dict) -> list[str]:
    return [t.strip().lower() for t in row["hashtags"].split(",") if t.strip()]


def run_log_stats(test_id: str) -> dict:
    """Pull the run summary and language-filter line out of the run's log."""
    stats: dict = {}
    for log in sorted((RUNS / test_id / "logs").glob("*.log")):
        text = log.read_text(encoding="utf-8", errors="replace")
        for key, label in [("returned", "Posts returned by source"),
                           ("ineligible", "Posts skipped (ineligible)"),
                           ("account_cap", "Posts skipped (account cap)")]:
            m = re.search(re.escape(label) + r"\s*:\s*(\d+)", text)
            if m:
                stats[key] = stats.get(key, 0) + int(m.group(1))
        m = re.search(r"Language filter \(.*?\): (\d+) checked, (\d+) kept, "
                      r"(\d+) rejected, (\d+) undetermined", text)
        if m:
            stats["lang_checked"], stats["lang_kept"], stats["lang_rejected"], \
                stats["lang_undetermined"] = map(int, m.groups())
    return stats


def relevance(row: dict, searched: list[str]) -> tuple[bool, bool]:
    """Return (names a conflict actor, uses war vocabulary), ignoring the searched tag(s)."""
    searched = [s.lower() for s in searched]
    caption = row["caption"].lower()
    for s in searched:
        caption = caption.replace("#" + s, " ")
    hashtags = [t for t in tags_of(row) if t not in searched]
    words = re.findall(r"[^\W_]+", caption)
    tokens = words + hashtags
    actor = any(term in tok for tok in tokens for term in ACTOR_TERMS) or \
        any(w in ACTOR_WORDS for w in words)
    war = any(term in tok for tok in tokens for term in WAR_TERMS) or \
        any(w in WAR_WORDS for w in words) or \
        any(h.endswith("war") or h.startswith("war") for h in hashtags)
    return actor, war


# ---------------------------------------------------------------------------
# Statistics (standard library only)
# ---------------------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def chi2_sf(x: float, df: int) -> float:
    """Upper-tail probability of the chi-square distribution."""
    if x <= 0:
        return 1.0
    a, x2 = df / 2.0, x / 2.0
    if x2 < a + 1:  # series for the lower regularised gamma
        term = total = 1.0 / a
        n = a
        for _ in range(500):
            n += 1
            term *= x2 / n
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        return 1.0 - total * math.exp(-x2 + a * math.log(x2) - math.lgamma(a))
    # continued fraction for the upper regularised gamma
    b = x2 + 1 - a
    c, d = 1 / 1e-300, 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        h *= d * c
        if abs(d * c - 1) < 1e-15:
            break
    return math.exp(-x2 + a * math.log(x2) - math.lgamma(a)) * h


def chi2_test(table: list[list[int]]) -> tuple[float, int, float, float]:
    """Pearson chi-square test of independence -> (chi2, df, p, Cramer's V)."""
    rows = [r for r in table if sum(r) > 0]
    total = sum(map(sum, rows))
    col = [sum(r[j] for r in rows) for j in range(len(rows[0]))]
    chi = 0.0
    for r in rows:
        rs = sum(r)
        for j, obs in enumerate(r):
            exp = rs * col[j] / total
            if exp > 0:
                chi += (obs - exp) ** 2 / exp
    df = (len(rows) - 1) * (len(col) - 1)
    v = math.sqrt(chi / (total * (min(len(rows), len(col)) - 1)))
    return chi, df, chi2_sf(chi, df), v


def two_prop(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float]:
    """Two-sided two-proportion z-test -> (z, p)."""
    p = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 0.0, 1.0
    z = (k1 / n1 - k2 / n2) / se
    return z, math.erfc(abs(z) / math.sqrt(2))


def tvd(a: Counter, b: Counter) -> float:
    """Total variation distance between two categorical distributions (0..1)."""
    na, nb = sum(a.values()), sum(b.values())
    return 0.5 * sum(abs(a[k] / na - b[k] / nb) for k in set(a) | set(b))


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def fmt_p(p: float) -> str:
    return "< .001" if p < 0.001 else f"{p:.3f}"


def md_table(header: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
def main() -> None:
    OUT.mkdir(exist_ok=True)
    md: list[str] = ["# Parameter tests - replication results", ""]

    h_tests = {tag: f"H{i}_{TAG_LABEL[tag]}" for i, tag in enumerate(ALL_TAGS, 1)}
    samples = {tag: load_posts(tid) for tag, tid in h_tests.items()}
    missing = [t for t, rows in samples.items() if not rows]
    if missing:
        print("WARNING - no data yet for:", ", ".join("#" + t for t in missing))
    samples = {t: r for t, r in samples.items() if r}

    # ---------------- Claim 1 + 3: per-hashtag profile -------------------
    per_tag = []
    for tag, rows in samples.items():
        n = len(rows)
        ai = sum(r["has_ai_label"] == "1" for r in rows)
        gen = sum(r["ai_label_kind"] == "ai_generated" for r in rows)
        cre = sum(r["ai_label_kind"] == "creator_labelled" for r in rows)
        rel = [relevance(r, [tag]) for r in rows]
        actor = sum(a for a, _ in rel)
        war = sum(w for _, w in rel)
        either = sum(a or w for a, w in rel)
        lo, hi = wilson(ai, n)
        log = run_log_stats(h_tests[tag])
        per_tag.append({
            "hashtag": tag, "group": "war" if tag in WAR_TAGS else "snowball",
            "n": n, "ai_labelled": ai, "ai_rate": ai / n, "ai_ci_low": lo, "ai_ci_high": hi,
            "ai_generated": gen, "creator_labelled": cre,
            "relevant_actor": actor / n, "relevant_war_vocab": war / n,
            "relevant_any": either / n,
            "median_views": median(int(r["view_count"] or 0) for r in rows),
            "median_likes": median(int(r["like_count"] or 0) for r in rows),
            "median_shares": median(int(r["share_count"] or 0) for r in rows),
            "posts_returned": log.get("returned", ""),
            "unique_accounts": len({r["username"] for r in rows}),
        })
    with open(OUT / "per_hashtag.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(per_tag[0]))
        w.writeheader()
        w.writerows(per_tag)

    table = [[d["ai_labelled"], d["n"] - d["ai_labelled"]] for d in per_tag]
    chi, df, p, v = chi2_test(table)

    # Sensitivity: drop posts that were sampled by more than one tag's run.
    seen: Counter = Counter(r["post_id"] for rows in samples.values() for r in rows)
    dupes = sum(1 for c in seen.values() if c > 1)
    first_seen: set = set()
    table_dedup = []
    for tag, rows in samples.items():
        keep = []
        for r in rows:
            if r["post_id"] not in first_seen:
                first_seen.add(r["post_id"])
                keep.append(r)
        k = sum(r["has_ai_label"] == "1" for r in keep)
        table_dedup.append([k, len(keep) - k])
    chi_d, df_d, p_d, v_d = chi2_test(table_dedup)

    war_k = sum(d["ai_labelled"] for d in per_tag if d["group"] == "war")
    war_n = sum(d["n"] for d in per_tag if d["group"] == "war")
    sb_k = sum(d["ai_labelled"] for d in per_tag if d["group"] == "snowball")
    sb_n = sum(d["n"] for d in per_tag if d["group"] == "snowball")

    rates = sorted(per_tag, key=lambda d: -d["ai_rate"])
    md += ["## Claim 1 - The AI-label rate differs by hashtag", "",
           "Each hashtag was searched on its own with identical settings (see README). "
           "`has_ai_label` was measured, never used as a filter.", "",
           md_table(["Hashtag", "Group", "n", "AI-labelled", "Rate", "95% CI (Wilson)",
                     "Platform-detected", "Creator-disclosed"],
                    [[f"#{d['hashtag']}", d["group"], d["n"], d["ai_labelled"], pct(d["ai_rate"]),
                      f"{pct(d['ai_ci_low'])}-{pct(d['ai_ci_high'])}", d["ai_generated"],
                      d["creator_labelled"]] for d in rates]), "",
           f"- Range: {pct(rates[-1]['ai_rate'])} (#{rates[-1]['hashtag']}) to "
           f"{pct(rates[0]['ai_rate'])} (#{rates[0]['hashtag']}).",
           f"- Pearson chi-square test of independence (hashtag x AI label): "
           f"chi2({df}) = {chi:.2f}, p = {fmt_p(p)}, Cramer's V = {v:.2f}.",
           f"- Sensitivity, {dupes} post(s) sampled by more than one tag counted once: "
           f"chi2({df_d}) = {chi_d:.2f}, p = {fmt_p(p_d)}, V = {v_d:.2f}."]
    if war_n and sb_n:
        z, pz = two_prop(sb_k, sb_n, war_k, war_n)
        md.append(f"- Snowball tags pooled {pct(sb_k / sb_n)} ({sb_k}/{sb_n}) vs war tags pooled "
                  f"{pct(war_k / war_n)} ({war_k}/{war_n}): z = {z:.2f}, p = {fmt_p(pz)}.")
    md.append("")

    # ---------------- Claim 3: relevance ---------------------------------
    md += ["## Claim 3a - The hashtags return conflict-relevant content", "",
           "A post counts as relevant when its caption or other hashtags, **with the searched "
           "hashtag removed**, name a conflict party (Iran, Israel, Tehran, IRGC, IDF, "
           "Khamenei, Netanyahu, Hezbollah, Houthi...) or use war vocabulary (war, missile, "
           "strike, drone, nuclear, ceasefire...). Dictionaries are defined in `analyze.py`; "
           "`relevance_coding_sheet.csv` gives a random sample for checking by hand.", "",
           md_table(["Hashtag", "Names a conflict party", "War vocabulary", "Either (relevant)"],
                    [[f"#{d['hashtag']}", pct(d["relevant_actor"]), pct(d["relevant_war_vocab"]),
                      pct(d["relevant_any"])] for d in per_tag]), ""]

    # ---------------- Claim 3: snowball / popularity ----------------------
    co_rows = []
    for tag, rows in samples.items():
        n = len(rows)
        row = {"sample": tag, "n": n}
        for other in ALL_TAGS:
            row[other] = sum(other in tags_of(r) for r in rows) / n
        co_rows.append(row)
    with open(OUT / "cooccurrence.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["sample", "n"] + ALL_TAGS)
        w.writeheader()
        w.writerows(co_rows)

    # Wave-by-wave snowball among the study tags: a tag joins the next wave
    # when it appears on >= 2 posts of any sample already reached.
    reached, waves, frontier = {SEED}, [[SEED]], [SEED]
    while frontier:
        nxt = []
        for t in frontier:
            if t not in samples:
                continue
            for other in ALL_TAGS:
                if other not in reached and sum(other in tags_of(r) for r in samples[t]) >= 2:
                    reached.add(other)
                    nxt.append(other)
        if nxt:
            waves.append(nxt)
        frontier = nxt

    seed_rows = samples.get(SEED, [])
    seed_counts = Counter(t for r in seed_rows for t in set(tags_of(r)) if t != SEED)
    # Sort by count, then alphabetically, so tied tags always appear in the
    # same order (Counter's own tie order depends on Python's hash seed).
    seed_ranked = sorted(seed_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    topical = [(t, c) for t, c in seed_ranked if not GENERIC.search(t)]
    with open(OUT / "seed_cooccurring_tags.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank_topical", "hashtag", "posts", "share_of_seed_sample", "generic"])
        rank = 0
        for t, c in seed_ranked:
            g = bool(GENERIC.search(t))
            rank += 0 if g else 1
            w.writerow(["" if g else rank, t, c, round(c / len(seed_rows), 3), g])

    def rank_in_seed(t: str) -> str:
        for i, (tt, _) in enumerate(topical, 1):
            if tt == t:
                return f"#{i}"
        return "not present"

    # Reach of each tag across the OTHER tags' samples
    reach_rows = []
    for t in ALL_TAGS:
        others = [s for s in samples if s != t]
        n_tot = sum(len(samples[s]) for s in others)
        k_tot = sum(sum(t in tags_of(r) for r in samples[s]) for s in others)
        n_samples = sum(any(t in tags_of(r) for r in samples[s]) for s in others)
        reach_rows.append([f"#{t}", "war" if t in WAR_TAGS else "snowball",
                           f"{n_samples}/{len(others)}", pct(k_tot / n_tot) if n_tot else "-",
                           rank_in_seed(t)])
    reach_rows.sort(key=lambda r: -float(r[3].rstrip("%")) if r[3] != "-" else 0)

    md += ["## Claim 3b - #standwithiran and #freeiran are popular and found by snowballing", "",
           f"Snowball from the single seed **#{SEED}** (no forced AI label). A study tag joins the "
           "next wave when it appears on at least two posts of a sample already reached.", ""]
    for i, wv in enumerate(waves):
        md.append(f"- Wave {i}: " + ", ".join("#" + t for t in wv))
    unreached = [t for t in ALL_TAGS if t not in reached]
    if unreached:
        md.append("- Not reached: " + ", ".join("#" + t for t in unreached))
    md += ["", f"Top topical hashtags co-occurring with #{SEED} "
           f"(n = {len(seed_rows)}; platform tags such as #fyp removed; full list in "
           "`seed_cooccurring_tags.csv`):", "",
           md_table(["Rank", "Hashtag", "Posts", "Share of seed sample"],
                    [[i, f"#{t}", c, pct(c / len(seed_rows))]
                     for i, (t, c) in enumerate(topical[:15], 1)]), "",
           "How often each study tag turns up in the other eight tags' samples:", "",
           md_table(["Hashtag", "Group", "Samples it appears in", "Share of their posts",
                     f"Rank among #{SEED} co-tags"], reach_rows), ""]

    vol_path = OUT / "volume_probe.csv"
    if vol_path.exists():
        with open(vol_path, encoding="utf-8") as f:
            vol = list(csv.DictReader(f))
        by_tag = {d["hashtag"]: d for d in per_tag}
        vol.sort(key=lambda r: -int(r["posts_counted"]))
        md += ["Volume (popularity) - posts per hashtag in the study window, unfiltered, counted "
               "by `volume_probe.py` up to a cap of 2,100 per tag (\"2,100+\" = cap reached), "
               "with the median engagement of the H-test sample:", "",
               md_table(["Hashtag", "Group", "Posts in window", "Median views", "Median likes"],
                        [[f"#{r['hashtag']}", "war" if r["hashtag"] in WAR_TAGS else "snowball",
                          f"{int(r['posts_counted']):,}{'+' if r['reached_cap'] == 'True' else ''}",
                          by_tag.get(r["hashtag"], {}).get("median_views", "-"),
                          by_tag.get(r["hashtag"], {}).get("median_likes", "-")] for r in vol]), ""]

    # ---------------- Claim 2: language filter ----------------------------
    l_off, l_det = load_posts("L1_language_off"), load_posts("L2_language_detect")
    lf = LanguageFilter(target_languages=LANGUAGES, mode="detect")
    lang_rows = []

    def describe(rows: list[dict], label: str) -> dict:
        n = len(rows)
        ai = sum(r["has_ai_label"] == "1" for r in rows)
        rel = sum(any(relevance(r, ALL_TAGS)) for r in rows)
        return {"sample": label, "n": n, "ai_labelled": ai, "ai_rate": ai / n if n else 0,
                "relevant_rate": rel / n if n else 0,
                "median_views": median(int(r["view_count"] or 0) for r in rows) if n else 0,
                "regions": Counter((r["author_region"] or "?").upper() for r in rows),
                "tags": Counter(t for r in rows for t in tags_of(r) if t in ALL_TAGS)}

    md += ["## Claim 2 - Enforcing the language filter changes the data little", ""]
    if l_off and l_det:
        a, b = describe(l_off, "live: filter off"), describe(l_det, "live: filter detect")
        z, pz = two_prop(a["ai_labelled"], a["n"], b["ai_labelled"], b["n"])
        log = run_log_stats("L2_language_detect")
        lang_rows += [a, b]
        md += ["**(a) Two live runs**, same nine tags and settings, only `STUDY_LANGUAGE_MODE` "
               "differs (off vs detect en/fa/he/ar):", "",
               md_table(["", "Filter off", "Filter detect"],
                        [["Posts", a["n"], b["n"]],
                         ["AI-label rate", pct(a["ai_rate"]), pct(b["ai_rate"])],
                         ["Conflict-relevant", pct(a["relevant_rate"]), pct(b["relevant_rate"])],
                         ["Median views", a["median_views"], b["median_views"]],
                         ["Top regions", ", ".join(f"{k} {v}" for k, v in a["regions"].most_common(4)),
                          ", ".join(f"{k} {v}" for k, v in b["regions"].most_common(4))]]), "",
               f"- AI-label rate difference: z = {z:.2f}, p = {fmt_p(pz)}.",
               f"- Region distribution: total variation distance = {tvd(a['regions'], b['regions']):.2f} "
               "(0 = identical, 1 = no overlap).",
               f"- Study-tag mix: total variation distance = {tvd(a['tags'], b['tags']):.2f}."]
        if log.get("lang_checked"):
            md.append(f"- Detect run's own filter log: {log['lang_checked']} captions checked, "
                      f"{log['lang_rejected']} rejected ({pct(log['lang_rejected'] / log['lang_checked'])}), "
                      f"{log['lang_undetermined']} too short to classify and kept.")
        md.append("")
    else:
        md += ["(Language-test runs not collected yet.)", ""]

    # Paired check: run the identical detector over every post collected with
    # the filter OFF, so the same posts are compared with and without it.
    pool = {r["post_id"]: r for rows in list(samples.values()) + [l_off] for r in rows}
    pooled = list(pool.values())
    if pooled:
        kept = [r for r in pooled if lf.matches(r["caption"])[0]]
        before, after = describe(pooled, "paired: before filter"), describe(kept, "paired: after filter")
        lang_rows += [before, after]
        dropped = len(pooled) - len(kept)
        md += [f"**(b) Paired check** - the project's own language filter (langdetect, seeded) "
               f"applied offline to all {len(pooled)} unique posts collected with the filter off:", "",
               md_table(["", "Before filter", "After filter"],
                        [["Posts", before["n"], after["n"]],
                         ["AI-label rate", pct(before["ai_rate"]), pct(after["ai_rate"])],
                         ["Conflict-relevant", pct(before["relevant_rate"]), pct(after["relevant_rate"])],
                         ["Median views", before["median_views"], after["median_views"]]]), "",
               f"- Posts removed by the filter: {dropped} ({pct(dropped / len(pooled))}); "
               f"{lf.undetermined} captions were too short to classify and were kept.",
               f"- Region distribution shift: TVD = {tvd(before['regions'], after['regions']):.2f}; "
               f"study-tag mix shift: TVD = {tvd(before['tags'], after['tags']):.2f}.", ""]
    with open(OUT / "language_comparison.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["sample", "n", "ai_labelled", "ai_rate", "relevant_rate", "median_views",
                    "top_regions"])
        for d in lang_rows:
            w.writerow([d["sample"], d["n"], d["ai_labelled"], round(d["ai_rate"], 3),
                        round(d["relevant_rate"], 3), d["median_views"],
                        "; ".join(f"{k}:{v}" for k, v in d["regions"].most_common(6))])

    # ---------------- Hand-validation sheet --------------------------------
    rng = random.Random(42)
    with open(OUT / "relevance_coding_sheet.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["searched_hashtag", "post_id", "video_url", "caption", "hashtags",
                    "auto_actor", "auto_war_vocab", "auto_relevant", "manual_relevant (fill in 1/0)"])
        for tag, rows in samples.items():
            for r in rng.sample(rows, min(10, len(rows))):
                a_, w_ = relevance(r, [tag])
                w.writerow([tag, r["post_id"], r["video_url"], r["caption"], r["hashtags"],
                            int(a_), int(w_), int(a_ or w_), ""])

    # ---------------- Figure ----------------------------------------------
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=200)
        order = sorted(per_tag, key=lambda d: d["ai_rate"])
        y = range(len(order))
        colors = ["#2a6f97" if d["group"] == "war" else "#d17a22" for d in order]
        ax.barh(list(y), [d["ai_rate"] * 100 for d in order], color=colors, height=0.6)
        ax.errorbar([d["ai_rate"] * 100 for d in order], list(y),
                    xerr=[[(d["ai_rate"] - d["ai_ci_low"]) * 100 for d in order],
                          [(d["ai_ci_high"] - d["ai_rate"]) * 100 for d in order]],
                    fmt="none", ecolor="#333333", elinewidth=1, capsize=3)
        ax.set_yticks(list(y))
        # The plotting font has no flag glyphs, so spell the flag out.
        ax.set_yticklabels([f"#{d['hashtag']}".replace("\U0001F1EE\U0001F1F7", " (IR flag)")
                            for d in order])
        ax.set_xlabel("Posts carrying a TikTok AI label (%), 95% Wilson CI")
        ax.set_xlim(0, 100)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color="#2a6f97"),
                           plt.Rectangle((0, 0), 1, 1, color="#d17a22")],
                  labels=["War hashtags", "Snowball hashtags"], frameon=False, loc="lower right")
        ax.set_title(f"AI-label rate by hashtag (n = 50 per hashtag; chi2({df}) = {chi:.1f}, "
                     f"p {'< .001' if p < 0.001 else '= ' + format(p, '.3f')})", fontsize=9)
        fig.tight_layout()
        fig.savefig(OUT / "ai_rate_by_hashtag.png")
        md += ["![AI-label rate by hashtag](ai_rate_by_hashtag.png)", ""]
    except ImportError:
        pass

    (OUT / "RESULTS.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
