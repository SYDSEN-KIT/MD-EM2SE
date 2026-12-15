"""Fig. 4: option ranked first for each demand level and each weight on minimizing the time in the line.

For every demand level, the KPI means of the nine options are min-max scaled as in the MD-EM2SE ranking, so the
score of an option is linear in the weight and the weight at which the first place changes is found exactly
(on a 0.0001 grid) instead of on a coarse grid of weights.

usage: python make_fig4_hipe.py <results_dir> <out_dir>      (reads <results_dir>/sweep_demand_*/replication_results.csv)
"""
import glob
import json
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

res, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)


def short(name):
    s = re.search(r"Soldering schedule=([^|]+)", name).group(1)
    i = re.search(r"Oven switch-off=([^|]+)", name).group(1)
    s = "On demand" if "demand" in s else ("Two windows" if "Two" in s else "One window")
    i = "kept hot" if "end of window" in i else i.strip().replace("Off after ", "off after ")
    return f"{s}, {i}"


W = np.linspace(0, 1, 10001)          # weight on time in the line; the rest is on CO2 per job
levels, bands = [], {}
for d in sorted(glob.glob(f"{res}/sweep_demand_*"), key=lambda p: float(p.rsplit("_", 1)[1])):
    lv = float(d.rsplit("_", 1)[1])
    rep = pd.read_csv(f"{d}/replication_results.csv")
    m = rep.assign(cand=rep.candidate_name.map(short)).groupby("cand")[["CO2_per_job", "Lead_time"]].mean()
    scaled = (m.max() - m) / (m.max() - m.min())              # minimize: best 1, worst 0
    score = np.outer(1 - W, scaled.CO2_per_job) + np.outer(W, scaled.Lead_time)
    win = m.index[score.argmax(1)]
    cuts = [0] + [k for k in range(1, len(W)) if win[k] != win[k - 1]] + [len(W) - 1]
    bands[lv] = [(W[a], W[b], win[a]) for a, b in zip(cuts[:-1], cuts[1:])]
    levels.append(lv)
json.dump({f"{lv:g}": [[round(a, 4), round(b, 4), c] for a, b, c in bands[lv]] for lv in levels},
          open(f"{out}/fig4_boundaries.json", "w"), indent=1)
for lv in levels:
    print(f"{lv:g}: " + " | ".join(f"{a:.3f}-{b:.3f} {c}" for a, b, c in bands[lv]))

TEXT, GRID = "#1f1f1e", "#ffffff"
plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"], "font.size": 8,
                     "axes.linewidth": 0.6, "pdf.fonttype": 42, "axes.spines.top": False,
                     "axes.edgecolor": TEXT, "xtick.color": TEXT, "ytick.color": TEXT, "axes.labelcolor": TEXT,
                     "xtick.major.width": 0.6, "ytick.major.width": 0.6})
# colour = soldering schedule; lighter = oven kept hot until the end of the window
COL = {"On demand, off after 15 min idle": "#2a78d6", "On demand, kept hot": "#b9d4f3",
       "On demand, off after 1 h idle": "#6aa3e6",
       "Two windows, off after 15 min idle": "#eb6834", "Two windows, kept hot": "#f7c4ad",
       "Two windows, off after 1 h idle": "#f19a74",
       "One window, off after 15 min idle": "#123f78", "One window, kept hot": "#8ea7c9",
       "One window, off after 1 h idle": "#4d6f9f"}
STEP = 0.5
fig, ax = plt.subplots(figsize=(3.4, 2.55))
for lv in levels:
    for a, b, c in bands[lv]:
        ax.add_patch(plt.Rectangle((lv - STEP / 2 - 0.005, a), STEP + 0.01, b - a, facecolor=COL[c], lw=0))
ax.set_xlim(levels[0] - STEP / 2, levels[-1] + STEP / 2)
ax.set_ylim(0, 1)
ax.set_xticks(range(1, 8))
ax.set_yticks([0, 0.25, 0.5, 0.75, 1])
ax.set_yticklabels(["0", "0.25", "0.5", "0.75", "1"])
ax.set_xlabel("Jobs per production day")
ax.set_ylabel("Weight on minimizing time in the line")
r = ax.twinx()
r.set_ylim(1, 0)
r.set_yticks([0, 0.25, 0.5, 0.75, 1])
r.set_yticklabels(["0", "0.25", "0.5", "0.75", "1"])
r.set_ylabel("Weight on minimizing CO$_2$ per job")
r.spines["top"].set_visible(False)

ax.axvline(2, color=GRID, ls=(0, (2, 2)), lw=0.8)
ax.axhline(0.5, color=GRID, ls=(0, (2, 2)), lw=0.8)
ax.text(2.1, 0.015, "calibrated demand", color=GRID, fontsize=6.5, rotation=90, va="bottom")
ax.text(7.7, 0.512, "equal weights", color=GRID, fontsize=6.5, ha="right", va="bottom")

LABELS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fig4_labels.json")))
for c, (x, y, tx, ty) in LABELS.items():      # region label, optionally with a leader line from (x, y)
    dark = COL[c] in ("#2a78d6", "#123f78", "#eb6834", "#4d6f9f") or tx is not None   # leader labels sit on blue
    color = "white" if dark else TEXT
    text = c.replace(", ", ",\n")
    if tx is None:
        ax.text(x, y, text, color=color, ha="center", va="center", fontsize=7, linespacing=1.05)
    else:
        ax.annotate(text, xy=(x, y), xytext=(tx, ty), color=color, ha="center", va="center", fontsize=7,
                    linespacing=1.05, arrowprops=dict(arrowstyle="-", color=color, lw=0.6, shrinkA=1, shrinkB=0))

fig.tight_layout(pad=0.2)
for ext in ("pdf", "png"):
    fig.savefig(f"{out}/fig4_decision_map_hipe.{ext}", dpi=600 if ext == "png" else None, bbox_inches="tight",
                pad_inches=0.02)
