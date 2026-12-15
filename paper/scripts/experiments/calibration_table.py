"""Calibration of the demand and of the idle time before switch-off of the current practice.

Heat on demand, switch-off after 0.1 ... 4 h idle or at the end of the day, at 1 ... 5 jobs per production day
(n = 20 each, paper/results/calibration/). Each grid point is compared with the measured oven use in HIPE
(paper/data/hipe/daily_pattern.json: 3.18 h switched on and 1.67 heating sessions per production day).
The closest point, 2 jobs per day with switch-off after 1 h idle, is taken as the current practice.

Produce the runs first (from the repository root):
    for j in 1 1.5 2 2.5 3 4 5; do
        MDEM2SE_RESULTS=paper/results/calibration python paper/scripts/experiments/experiments_hipe_line.py . timeout $j 20
    done
usage: python paper/scripts/experiments/calibration_table.py
"""
import glob
import json
import re

import pandas as pd

target = json.load(open("paper/data/hipe/daily_pattern.json"))["SolderingOven_sessions"]
HOT, STARTS = target["hours_on_per_production_day"], target["sessions_per_production_day"]
rows = []
for d in glob.glob("paper/results/calibration/sweep_timeout_*"):
    jobs = float(re.search(r"_([0-9.]+)$", d).group(1))
    r = pd.read_csv(f"{d}/replication_results.csv")
    days = r.horizon / 24
    r["idle"] = r.candidate_name.str.extract(r"Oven switch-off=([^|]+)")[0].str.strip()
    r["hot_h_per_day"] = (r.Time_oven_hot_idle + r.Time_oven_heating + r.Time_soldering) / days
    r["starts_per_day"] = r.Oven_starts / days
    g = r.groupby("idle")[["hot_h_per_day", "starts_per_day"]].mean().reset_index()
    g.insert(0, "jobs_per_day", jobs)
    rows.append(g)
df = pd.concat(rows)
df["distance"] = ((df.hot_h_per_day - HOT) / HOT) ** 2 + ((df.starts_per_day - STARTS) / STARTS) ** 2
df = df.sort_values("distance")
df.round(3).to_csv("paper/results/analysis/calibration.csv", index=False)
print(f"measured: {HOT} h switched on, {STARTS} sessions per production day")
print(df.head(6).round(3).to_string(index=False))
