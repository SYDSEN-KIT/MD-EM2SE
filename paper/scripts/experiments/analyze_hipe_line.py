"""Analysis and figures for the HIPE soldering line case study (stored runs in paper/results/).

usage: python analyze_hipe_line.py <repo_root>
env: MDEM2SE_RESULTS (default paper/results), MDEM2SE_FIG, MDEM2SE_BASE (reference policy)
"""
import glob
import json
import os
import re
import sys

import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

repo = sys.argv[1]
sys.path.insert(0, os.path.join(repo, "dt_experiment_generator_mdpnml"))
os.chdir(repo)
from run_mdpyspn_experiment import rank_candidates

RES = os.environ.get("MDEM2SE_RESULTS", "paper/results")
TAB = f"{RES}/analysis"
FIG = os.environ.get("MDEM2SE_FIG", "paper/figures")
BASE = os.environ.get("MDEM2SE_BASE", "On demand | 1 h idle")
os.makedirs(TAB, exist_ok=True)
os.makedirs(FIG, exist_ok=True)
HIPE_HOT_H, HIPE_STARTS = 3.2, 1.67      # 115 h / 36 days and 60 sessions / 36 days

TEXT, MUTED, GRID = "#1f1f1e", "#6b6a64", "#e4e3de"
plt.rcParams.update({"font.family": "sans-serif", "font.size": 8, "axes.linewidth": 0.6, "pdf.fonttype": 42,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": TEXT,
                     "xtick.color": TEXT, "ytick.color": TEXT, "axes.labelcolor": TEXT})
KPIS = ["CO2_per_job", "Energy_per_job", "Lead_time", "Completed_jobs", "Starts_per_day", "Hot_h_per_day"]
RANK_KPIS = lambda w: [{"name": "CO2_per_job", "direction": "minimize", "weight": w},
                       {"name": "Lead_time", "direction": "minimize", "weight": 1 - w}]


def short(name):
    s = re.search(r"Soldering schedule=([^|]+)", name).group(1)
    i = re.search(r"Oven switch-off=([^|]+)", name).group(1).strip()
    s = "On demand" if "demand" in s else ("Two windows" if "Two" in s else "One window")
    i = "end of window" if "end of window" in i else i.replace("Off after ", "")
    return f"{s} | {i}"


def tci(x):
    x = np.asarray(x, float)
    return stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else np.nan


def load(d):
    rep = pd.read_csv(os.path.join(d, "replication_results.csv"))
    rep["cand"] = rep["candidate_name"].map(short)
    days = rep["horizon"] / 24.0
    rep["Starts_per_day"] = rep["Oven_starts"] / days
    if "Time_oven_hot_idle" in rep:  # not recorded in the main experiment
        rep["Hot_h_per_day"] = (rep["Time_oven_hot_idle"] + rep["Time_oven_heating"] + rep["Time_soldering"]) / days
    return rep


def summary(rep):
    rows = []
    for c, g in rep.groupby("cand", sort=False):
        row = {"cand": c, "n": len(g)}
        for k in [k for k in KPIS if k in rep]:
            row[k], row[k + "_ci"] = g[k].mean(), tci(g[k])
        rows.append(row)
    return pd.DataFrame(rows)


def paired(rep, base=BASE):
    b = rep[rep.cand == base].set_index("seed").sort_index()
    rows = []
    for c, g in rep.groupby("cand", sort=False):
        g = g.set_index("seed").loc[b.index]
        row = {"cand": c}
        for k in ["CO2_per_job", "Lead_time", "Completed_jobs", "Starts_per_day"]:
            d = 100 * (g[k] - b[k]) / b[k].mean()
            row[k + "_pct"], row[k + "_pct_ci"] = d.mean(), tci(d)
        row["Lead_time_h"], row["Lead_time_h_ci"] = (g.Lead_time - b.Lead_time).mean(), tci(g.Lead_time - b.Lead_time)
        rows.append(row)
    return pd.DataFrame(rows)


def winner(rep, w):
    summ = rep.groupby("cand").agg(CO2_per_job_mean=("CO2_per_job", "mean"), Lead_time_mean=("Lead_time", "mean"))
    summ = summ.reset_index().rename(columns={"cand": "candidate_name"})
    summ["candidate_id"] = summ.candidate_name
    plan = {"experiment_tuples": [{"kpis": RANK_KPIS(w), "evaluation": {"normalize_kpis": True}}]}
    return rank_candidates(summ, plan).candidate_name.iloc[0]


def bootstrap_wins(rep, w=0.5, B=1000):
    seeds = rep.seed.unique(); rng = np.random.default_rng(0); wins = {}
    groups = {c: g.set_index("seed") for c, g in rep.groupby("cand")}
    for _ in range(B):
        s = rng.choice(seeds, len(seeds), replace=True)     # paired resampling keeps common random numbers
        sub = pd.concat([g.loc[s].assign(cand=c) for c, g in groups.items()])
        k = winner(sub, w); wins[k] = wins.get(k, 0) + 1
    return {k: round(100 * v / B, 1) for k, v in sorted(wins.items(), key=lambda x: -x[1])}


def md(df):
    cells = [[str(c) for c in df.columns]] + [[f"{v:.3g}" if isinstance(v, float) else str(v) for v in r]
                                              for r in df.itertuples(index=False)]
    lines = ["| " + " | ".join(r) + " |" for r in cells]
    lines.insert(1, "|" + "---|" * len(df.columns))
    return "\n".join(lines)


report = []
jpd = lambda d: float(re.search(r"_([0-9.]+)$", d).group(1))

# ---------------------------------------------------------------- main experiment
main_dirs = sorted(glob.glob(f"{RES}/main_n*"))
if main_dirs:
    rep = load(main_dirs[-1])
    s, p = summary(rep), paired(rep)
    s.to_csv(f"{TAB}/main_summary.csv", index=False); p.to_csv(f"{TAB}/main_paired.csv", index=False)
    report += [f"## Main experiment ({main_dirs[-1]}, n={int(s.n.iloc[0])})\n", md(s.round(3)),
               f"\nPaired change vs. {BASE} (%, 95% CI):\n", md(p.round(2))]
    for w in (0.25, 0.5, 0.75):
        report.append(f"\nWinner at CO2 weight {w}: {winner(rep, w)}")
    bw = bootstrap_wins(rep)
    report.append(f"\nBootstrap first place (equal weights, 1000 resamples): {bw}")
    json.dump(bw, open(f"{TAB}/main_bootstrap.json", "w"), indent=1)

# ---------------------------------------------------------------- demand sweep + decision map
sweeps = sorted(glob.glob(f"{RES}/sweep_demand_*"), key=jpd)
if sweeps:
    W = np.round(np.arange(0, 1.0001, 0.025), 3)
    levels, rows, stab = [], [], {}
    for d in sweeps:
        rep = load(d); lv = jpd(d); levels.append(lv)
        s, p = summary(rep), paired(rep)
        for _, r in s.iterrows():
            rows.append({"jobs_per_day": lv, **r.to_dict(), **p.set_index("cand").loc[r.cand].to_dict()})
        stab[lv] = {"win_by_w": {float(w): winner(rep, w) for w in W}, "bootstrap_eq": bootstrap_wins(rep, 0.5, 300)}
        print("sweep", lv, stab[lv]["bootstrap_eq"], flush=True)
    sw = pd.DataFrame(rows); sw.to_csv(f"{TAB}/demand_sweep.csv", index=False)
    json.dump({str(k): v for k, v in stab.items()}, open(f"{TAB}/decision_map.json", "w"), indent=1)
    report.append("\n## Demand sweep\n")
    report.append(md(sw[["jobs_per_day", "cand", "CO2_per_job", "Lead_time", "Hot_h_per_day", "Starts_per_day",
                         "CO2_per_job_pct", "Lead_time_h"]].round(3)))
    report.append("\nBootstrap first place at equal weights: " + json.dumps({k: v["bootstrap_eq"] for k, v in stab.items()}))

    # decision map: winner for every (demand, weight on CO2)
    winners = sorted({v for lv in levels for v in stab[lv]["win_by_w"].values()},
                     key=lambda c: (["On demand", "Two windows", "One window"].index(c.split(" | ")[0]), c))
    palette = ["#2a78d6", "#1baf7a", "#eb6834", "#104281", "#e8b10c", "#8a5cd1", "#6b6a64", "#d14d8a", "#4fb3c9"]
    col = {c: palette[i] for i, c in enumerate(winners)}
    fig, ax = plt.subplots(figsize=(3.5, 2.5))
    for i, lv in enumerate(levels):
        for j, w in enumerate(W):
            c = stab[lv]["win_by_w"][float(w)]
            ax.add_patch(plt.Rectangle((i - 0.5, w - 0.0125), 1, 0.025, color=col[c], lw=0))
    ax.set_xlim(-0.5, len(levels) - 0.5); ax.set_ylim(-0.0125, 1.0125)
    ax.set_xticks(range(len(levels))); ax.set_xticklabels([f"{lv:g}" for lv in levels])
    ax.set_xlabel("Jobs per production day"); ax.set_ylabel("Weight on CO$_2$ per job\n(rest: time in line)")
    fig.legend(handles=[Patch(color=col[c], label=c) for c in winners], loc="lower center", ncol=2, frameon=False,
               fontsize=6.5, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.05 + 0.045 * ((len(winners) + 1) // 2), 1, 1))
    for ext in ("png", "pdf"):
        fig.savefig(f"{FIG}/decision_map.{ext}", dpi=300)
    plt.close(fig)

    # CO2 and time in line vs demand for the policies
    fig, axs = plt.subplots(1, 2, figsize=(7, 2.4))
    for c, g in sw.groupby("cand", sort=False):
        ls = "-" if c.startswith("On demand") else ("--" if c.startswith("Two") else ":")
        mk = {"end of window": "o", "1 h idle": "s", "15 min idle": "^"}[c.split(" | ")[1]]
        axs[0].plot(g.jobs_per_day, g.CO2_per_job, ls=ls, marker=mk, ms=3, lw=1, label=c)
        axs[1].plot(g.jobs_per_day, g.Lead_time, ls=ls, marker=mk, ms=3, lw=1)
    axs[0].set_ylabel("CO$_2$ per job (kg)"); axs[1].set_ylabel("Time in line (h)")
    for a in axs:
        a.set_xlabel("Jobs per production day"); a.grid(axis="y", color=GRID, lw=0.6)
    fig.legend(loc="center right", fontsize=6, frameon=False)
    fig.tight_layout(rect=(0, 0, 0.78, 1))
    for ext in ("png", "pdf"):
        fig.savefig(f"{FIG}/kpis_vs_demand.{ext}", dpi=300)
    plt.close(fig)

# ---------------------------------------------------------------- robustness / horizon
for pattern, title in [("hold_*", "Holding power"), ("warm_*", "Warm restart"), ("solder_x*", "Soldering time"),
                       ("horizon_*", "Horizon"), ("sweep_timeout_*", "Idle time before switch-off")]:
    for d in sorted(glob.glob(f"{RES}/{pattern}")):
        rep = load(d)
        base = BASE if BASE in set(rep.cand) else rep.cand.iloc[0]
        s, p = summary(rep), paired(rep, base)
        report.append(f"\n## {title}: {os.path.basename(d)} (n={int(s.n.iloc[0])})\n")
        report.append(md(s[["cand", "CO2_per_job", "Lead_time", "Hot_h_per_day", "Starts_per_day"]].merge(
            p[["cand", "CO2_per_job_pct", "CO2_per_job_pct_ci", "Lead_time_h", "Lead_time_h_ci"]]).round(3)))
        if "timeout" not in pattern:
            report.append(f"\nWinner at w=0.25/0.5/0.75: {[winner(rep, w) for w in (0.25, 0.5, 0.75)]}")

open(f"{TAB}/report.md", "w", encoding="utf-8").write("\n".join(report))
print("\n".join(report))
