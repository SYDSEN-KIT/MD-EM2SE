"""Correctness checks for the HIPE soldering line.

1. Energy balance: MDPySPN's Energy total vs. power x time spent in each powered state.
2. Time in line: the automatically derived value (Little's law) vs. per-order times from the event log.

usage: python validate_hipe_line.py <repo_root> [replications]
"""
import io
import json
import os
import random
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
import pandas as pd

repo = sys.argv[1]
reps = int(sys.argv[2]) if len(sys.argv) > 2 else 30
sys.path.insert(0, os.path.join(repo, "dt_experiment_generator_mdpnml"))
os.chdir(repo)
import run_mdpyspn_experiment as R
from mdpnml_to_decision_schema import compute_entity_weights

MODEL = os.environ.get("MDEM2SE_MODEL", "examples/hipe_soldering_line.mdpnml")
H = 672.0
RES = os.environ.get("MDEM2SE_RESULTS", "paper/results")
H = float(os.environ.get("MDEM2SE_HORIZON", H))
OUT = f"{RES}/analysis"
os.makedirs(OUT, exist_ok=True)

# Option settings exactly as used in the experiments
plan = json.load(open(sorted(__import__("glob").glob(f"{RES}/main_n*"))[-1] + "/experiment_tuple_set_W.json"))
with redirect_stdout(io.StringIO()):
    _, md = R.parse_mdpnml_to_mdspn_and_metadata(MODEL)
weights, sinks = compute_entity_weights(md)

rows = []
for tup in plan["experiment_tuples"]:
    ch = tup["candidate"]["changes"]
    name = tup["candidate"]["candidate_name"]
    with redirect_stdout(io.StringIO()):
        _, mdc = R.parse_mdpnml_to_mdspn_and_metadata(
            MODEL, place_token_overrides=ch["place_tokens"],
            transition_distribution_overrides=ch["transition_distributions"],
            dimension_impact_overrides=ch["dimension_impacts"])
    power = {}
    for t in mdc["transitions"]:
        for imp in t["impacted_dimensions"]:
            if imp["name"] == "Energy" and imp["impact_type"] == "rate":
                power[t["name"]] = float(imp["impact_value"])
    state_power = {  # place -> the transition whose rate applies while a token is there
        "Shift active": power["Shift ends"],
        "Soldering oven hot and idle": power["Start soldering"],
        "Soldering oven switched off": power["Heat oven for waiting boards"],
        "Soldering oven heating up": power["Oven heat-up"],
        "Boards in soldering oven": power["Reflow soldering"],
        "Boards in manual rework": power["Manual rework"],
    }
    for seed in range(1000, 1000 + reps):
        random.seed(seed); np.random.seed(seed); R.set_crn_seed(seed)
        with redirect_stdout(io.StringIO()):
            spn, _ = R.parse_mdpnml_to_mdspn_and_metadata(
                MODEL, place_token_overrides=ch["place_tokens"],
                transition_distribution_overrides=ch["transition_distributions"],
                dimension_impact_overrides=ch["dimension_impacts"])
        with tempfile.TemporaryDirectory() as d:
            run = Path(d) / "run"; run.mkdir()
            R.ensure_mdpyspn_output_dirs(run)
            with R.temporary_cwd(run), redirect_stdout(io.StringIO()):
                R.simulate(spn, max_time=H, verbosity=0, protocol=False, event_log=True, Dimensions=spn.dimensions)
            log = pd.read_csv(Path(d) / "output" / "event_logs" / "event_log.csv")
        R.set_crn_seed(None)
        s = R.collect_simulation_state(spn, H)
        expected = sum(p * s["time_in_state"][place] for place, p in state_power.items())
        flow = {"source": "x", "aggregation": "flow_time", "wip_weights": weights, "exit_places": sinks}
        little = R.extract_kpi_value(s, flow)
        start = log[log.Event == "Job arrival"].groupby("ID").Time_Stamp.min()
        end = log[log.Event.isin(["Pass inspection", "Scrap defective boards"])].groupby("ID").Time_Stamp.max()
        direct = (end - start.reindex(end.index)).dropna()
        rows.append({"candidate": name, "seed": seed, "energy_sim": s["dimension_totals"]["Energy"],
                     "energy_balance": expected, "time_in_line_derived": little, "time_in_line_log": direct.mean(),
                     "orders_out": len(direct)})
    print("checked", name, flush=True)

df = pd.DataFrame(rows)
df["energy_diff_pct"] = 100 * (df.energy_sim - df.energy_balance) / df.energy_balance
df["time_diff_pct"] = 100 * (df.time_in_line_derived - df.time_in_line_log) / df.time_in_line_log
df.to_csv(f"{OUT}/model_checks.csv", index=False)
agg = df.groupby("candidate").agg(energy_diff_mean=("energy_diff_pct", "mean"),
                                  energy_diff_max_abs=("energy_diff_pct", lambda x: x.abs().max()),
                                  time_diff_mean=("time_diff_pct", "mean"),
                                  time_diff_max_abs=("time_diff_pct", lambda x: x.abs().max()))
agg.to_csv(f"{OUT}/model_checks_summary.csv")
print(agg.round(3).to_string())
print("overall: energy |diff| mean %.3f%%, time |diff| mean %.3f%%" %
      (df.energy_diff_pct.abs().mean(), df.time_diff_pct.abs().mean()))
