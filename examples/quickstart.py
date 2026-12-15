"""Quickstart: the MD-EM2SE chain in a few lines of Python, on the soldering-line case study (paper/).

    A_MD -> M_MD + Gamma_MD -> I_req,MD -> I -> W_MD -> Y_MD -> D*

1. read the MDPNML file and derive the model summary and the decision-input requirements (run_pipeline)
2. complete the decision input: choose KPIs and weights, define decision options
3. generate the experiment tuples W (all combinations of options x replications)
4. run them in MDPySPN and rank the candidates

usage (from the repository root):  python examples/quickstart.py [replications]
Takes about one minute with the default of 5 replications.
"""
import csv
import io
import json
import os
import sys
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "dt_experiment_generator_mdpnml"))
from mdpnml_to_decision_schema import run_pipeline                     # noqa: E402
from decision_alternatives import build_alternative_variables          # noqa: E402
from generate_md_experiment_tuples import generate_experiment_tuples   # noqa: E402
from run_mdpyspn_experiment import execute_experiment_pipeline         # noqa: E402

MODEL = os.path.join(ROOT, "examples", "hipe_soldering_line.mdpnml")
OUT = os.path.join(ROOT, "examples", "quickstart_output")
REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 5

# ---------------------------------------------------------------- 1. model summary and requirements
with redirect_stdout(io.StringIO()):
    run_pipeline(MODEL, output_dir=OUT)
req = json.load(open(os.path.join(OUT, "decision_input_requirements.json")))
print("KPIs suggested by the model:")
for k in req["kpis"]:
    print("  ", k["name"])

# ---------------------------------------------------------------- 2. decision input I
# KPIs: CO2 per completed job (Energy x grid emission factor) and the structurally derived time in the line
by_name = {k["name"]: k for k in req["kpis"]}
for k in req["kpis"]:
    k["selected"] = False
co2 = dict(by_name["Energy_per_Completed jobs"], name="CO2_per_job", weights={"Energy": 0.363},
           direction="minimize", weight=0.5, selected=True)
lead = dict(by_name["mean_lead_time"], name="Lead_time", direction="minimize", weight=0.5, selected=True)
req["kpis"] += [co2, lead]

# Decision options: each row sets one model setting of one option (same format as the table in the app).
# The file holds the 3 soldering schedules x 3 switch-off rules of the case study; here we keep two of each.
with open(os.path.join(ROOT, "examples", "decision_options.csv"), newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
keep = {"Heat on demand (07:00-18:00)", "Two soldering windows (11:00, 15:30)",
        "Off after 1 h idle", "Off after 15 min idle"}
rows = [r for r in rows if r["option"] in keep]
for v in req["decision_variables"]:
    v["selected"] = False                    # single-parameter suggestions are not used here
req["decision_variables"] += build_alternative_variables(rows, req["bindable_parameters"])
req["experiment_settings"].update({"horizon": 672, "time_unit": "hours", "replications": REPS, "warm_up": 0,
                                   "confidence_level": 0.95, "seed_strategy": "common_random_numbers"})

# ---------------------------------------------------------------- 3. experiment tuples W
plan = generate_experiment_tuples(req)
plan_file = os.path.join(OUT, "experiment_tuple_set_W.json")
json.dump(plan, open(plan_file, "w"), indent=2)
print(f"\n{plan['number_of_candidates']} candidates x {REPS} replications")

# ---------------------------------------------------------------- 4. run and rank
with redirect_stdout(io.StringIO()):
    execute_experiment_pipeline(MODEL, plan_file, output_dir=OUT)
print("\nRanked candidates (equal weights on CO2 per job and time in line):")
with open(os.path.join(OUT, "candidate_ranking.csv"), newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        print(f"  {r.get('rank', '?'):>2}  {r['candidate_name']:<95}  score {float(r['weighted_score']):.3f}")
print(f"\nAll outputs are in {OUT}")
