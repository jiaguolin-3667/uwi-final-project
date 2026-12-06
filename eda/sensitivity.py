"""How stable is the priority top 10 when the weights move?

The priority score is a weighted sum of five percentile ranks (spark/gold.py WEIGHTS). The weights are a
judgement call, so this script asks how much the top 10 depends on them:

  1. one at a time  each weight x0.5 and x1.5 (the others rescaled to keep the sum at 1)
  2. leave one out  drop each component entirely
  3. random         2,000 weight vectors from a Dirichlet centred on the chosen weights
                    (concentration 20: typical draws move each weight by roughly +-30 to 50 %)
  4. equal weights  0.2 each

For every scenario: how many of the baseline top 10 stay in the top 10. Across the random draws: how often
each NTA lands in the top 10. Output: eda/sensitivity.md and eda/figures/sensitivity_top10.png

Usage: ./run.sh eda/sensitivity.py
"""
import duckdb
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DATA = "data"
WEIGHTS = {"rate_pct": 0.35, "repeat_pct": 0.25, "severe_pct": 0.2, "slow_pct": 0.1, "rain_pct": 0.1}
LABEL = {"rate_pct": "rate", "repeat_pct": "repeat", "severe_pct": "severe", "slow_pct": "slow", "rain_pct": "rain"}
N_DRAWS, CONCENTRATION, TOP = 2000, 20, 10


def main():
    df = duckdb.sql(f"""select nta2020, ntaname, boroname, priority_score, {', '.join(WEIGHTS)}
                        from read_parquet('{DATA}/gold/priority_v0/*.parquet')""").df()
    comps = list(WEIGHTS)
    X = df[comps].fillna(0.0).to_numpy()
    base_w = np.array([WEIGHTS[c] for c in comps])

    def top(w):
        return set(np.argsort(-(X @ w), kind="stable")[:TOP])

    base = top(base_w)
    # Recomputing the baseline must reproduce gold.priority_v0
    assert np.allclose(100 * X @ base_w, df["priority_score"].to_numpy(), atol=0.051)

    scenarios = []
    for i, c in enumerate(comps):
        for f in (0.5, 1.5):
            w = base_w.copy()
            w[i] *= f
            scenarios.append((f"{LABEL[c]} x{f}", w / w.sum()))
    for i, c in enumerate(comps):
        w = base_w.copy()
        w[i] = 0
        scenarios.append((f"without {LABEL[c]}", w / w.sum()))
    scenarios.append(("equal weights", np.full(len(comps), 1 / len(comps))))
    rows = [(name, " / ".join(f"{x:.2f}" for x in w), len(top(w) & base)) for name, w in scenarios]

    rng = np.random.default_rng(32030)
    draws = rng.dirichlet(base_w * CONCENTRATION, N_DRAWS)
    hits = np.zeros(len(df))
    overlap = []
    for w in draws:
        t = top(w)
        hits[list(t)] += 1
        overlap.append(len(t & base))
    overlap = np.array(overlap)
    df["top10_share"] = hits / N_DRAWS
    df["in_base_top10"] = [i in base for i in range(len(df))]
    df["base_rank"] = df["priority_score"].rank(ascending=False, method="first").astype(int)
    freq = df[df["top10_share"] > 0].sort_values(["top10_share", "priority_score"], ascending=False)

    # Figure: how often each NTA is in the top 10 across the random weights
    shown = freq.head(18).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 6))
    colors = ["#1F6F8B" if b else "#E3A23B" for b in shown["in_base_top10"]]
    ax.barh([f"{n} ({b[:2]})" for n, b in zip(shown["ntaname"], shown["boroname"])], 100 * shown["top10_share"],
            color=colors)
    ax.set_xlabel(f"% of {N_DRAWS:,} random weight vectors that put the NTA in the top 10")
    ax.set_xlim(0, 100)
    ax.set_title("Priority top 10 under random weights (blue = in the chosen-weights top 10)", fontsize=10)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig("eda/figures/sensitivity_top10.png", dpi=160)

    core = freq[freq["top10_share"] >= 0.9]
    lines = [
        "# Priority weights: how stable is the top 10?", "",
        f"Baseline weights (rate / repeat / severe / slow / rain): "
        f"{' / '.join(f'{x:.2f}' for x in base_w)}. {len(df)} residential NTAs, last 12 months.", "",
        "## Scenarios", "",
        "| Scenario | Weights (rate / repeat / severe / slow / rain) | Baseline top 10 kept |", "|---|---|---|",
        *[f"| {n} | {w} | {k} of {TOP} |" for n, w, k in rows], "",
        f"## {N_DRAWS:,} random weight vectors (Dirichlet, concentration {CONCENTRATION})", "",
        f"Baseline top 10 kept: median {int(np.median(overlap))}, 5th percentile {int(np.percentile(overlap, 5))}, "
        f"minimum {overlap.min()}. In {np.mean(overlap >= 8):.0%} of draws at least 8 of the 10 stay.", "",
        f"{len(core)} NTAs are in the top 10 in at least 90 % of draws: "
        + ", ".join(f"{n} ({s:.0%})" for n, s in zip(core["ntaname"], core["top10_share"])) + ".", "",
        "| NTA | Borough | Baseline rank | Score | In top 10 (share of draws) |", "|---|---|---|---|---|",
        *[f"| {r.ntaname} | {r.boroname} | {r.base_rank} | {r.priority_score:.1f} | {r.top10_share:.1%} |"
          for r in freq.head(20).itertuples()], "",
        "![top 10 frequency](figures/sensitivity_top10.png)", "",
    ]
    open("eda/sensitivity.md", "w").write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
