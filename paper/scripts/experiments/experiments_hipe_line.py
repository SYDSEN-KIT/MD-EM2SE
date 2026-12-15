"""Experiment programme for the HIPE soldering line (same pipeline as examples/quickstart.py).

run_pipeline (model summary) -> KPI suggestions -> decision options -> W -> MDPySPN runs -> ranking.
Decision: oven operating policy = soldering schedule x idle time before the oven is switched off (3 x 3).

usage: python experiments_hipe_line.py <repo_root> <experiment> [args]
  main <jobs_per_day> <reps>              the 9 policies at one demand level; at the demand of the model file
                                          (2 jobs per day) only the two decision variables and KPIs from the
                                          model summary are used
  demand <jobs_per_day> <reps>            same, stored as sweep_demand_<jobs_per_day>
  timeout <jobs_per_day> <reps>           heat on demand, switch-off after 0.1 ... 4 h idle or at end of day
  hold <kw> <jobs_per_day> <reps>         the 9 policies with the oven holding power set to <kw>
  warm <jobs_per_day> <reps>              the 9 policies with every restart costing a warm restart
                                          (5 min, switch-on cost 0.74 kWh instead of 1.11 kWh)
  solder <factor> <jobs_per_day> <reps>   the 9 policies with soldering time scaled by <factor>
  horizon <jobs_per_day> <reps> <hours>   the 9 policies with another horizon
"""
import io
import json
import os
import sys
from contextlib import redirect_stdout

repo = sys.argv[1]
sys.path.insert(0, os.path.join(repo, "dt_experiment_generator_mdpnml"))
os.chdir(repo)
from mdpnml_to_decision_schema import run_pipeline
from decision_alternatives import build_alternative_variables
from generate_md_experiment_tuples import generate_experiment_tuples
from run_mdpyspn_experiment import execute_experiment_pipeline

MODEL = os.environ.get("MDEM2SE_MODEL", "examples/hipe_soldering_line.mdpnml")
RESULTS = os.environ.get("MDEM2SE_RESULTS", "paper/results")
GRID_CO2 = 0.363
OUT = "Completed jobs"
HORIZON = 672.0
SHIFT_H = 9.0
MODEL_JOBS_PER_DAY = 2.0  # calibrated demand in the model file

# five daily phases: before window 1, window 1, between, window 2, after (hours from 07:00, sum 24)
SCHEDULES = [
    ("Heat on demand (07:00-18:00)", [0.001, 11.0, 0.001, 0.001, 12.997]),
    ("Two soldering windows (11:00, 15:30)", [4.0, 1.5, 3.0, 2.5, 13.0]),
    ("One soldering window (15:00)", [8.0, 3.0, 0.001, 0.001, 12.998]),
]
PHASES = ["Open first soldering window", "Close first soldering window", "Open second soldering window",
          "Close second soldering window", "Start next soldering day"]
IDLE = [("Off at end of window", 1.0e9), ("Off after 1 h idle", 1.0), ("Off after 15 min idle", 0.25)]
HOLD_PARAMS = ["impact: Start soldering -> Energy (rate)", "impact: Reflow soldering -> Energy (rate)",
               "impact: Switch off oven after idle time -> Energy (rate)",
               "impact: Switch off oven outside soldering window -> Energy (rate)"]


def base_request(out, oven_states=True):
    os.makedirs(out, exist_ok=True)
    with redirect_stdout(io.StringIO()):
        run_pipeline(MODEL, output_dir=out)
    req = json.load(open(os.path.join(out, "decision_input_requirements.json")))
    by_name = {k["name"]: k for k in req["kpis"]}
    for k in req["kpis"]:
        k["selected"] = False

    def pick(name, new_name, direction, weight, **extra):
        k = dict(by_name[name])
        k.update(name=new_name, direction=direction, weight=weight, selected=True, **extra)
        return k

    def state(place, new_name):
        return {"name": new_name, "source": place, "source_type": "place", "aggregation": "time_in_state",
                "direction": "minimize", "weight": 0.0, "selected": True}

    req["kpis"] += [
        pick(f"Energy_per_{OUT}", "CO2_per_job", "minimize", 0.5, weights={"Energy": GRID_CO2}),
        pick("mean_lead_time", "Lead_time", "minimize", 0.5),
        pick(f"Energy_per_{OUT}", "Energy_per_job", "minimize", 0.0),
        pick("total_Energy", "Energy_total", "minimize", 0.0),
        pick(f"final_tokens_in_{OUT}", "Completed_jobs", "maximize", 0.0),
        pick(f"Waste_per_{OUT}", "Waste_per_job", "minimize", 0.0),
        # heat-ups: firings of the heat-up transition (not suggested by the model summary)
        {"name": "Oven_starts", "source": "Oven heat-up", "source_type": "transition", "aggregation": "event_count",
         "direction": "minimize", "weight": 0.0, "selected": True},
    ]
    if oven_states:  # not suggested by the model summary; used for calibration and the oven hours of the checks
        req["kpis"] += [
            state("Soldering oven hot and idle", "Time_oven_hot_idle"),
            state("Soldering oven heating up", "Time_oven_heating"),
            state("Boards in soldering oven", "Time_soldering"),
            state("Shift active", "Time_shift"),
        ]
    for v in req["decision_variables"]:
        v["selected"] = False
    return req


def policy_rows(schedules=SCHEDULES, idle=IDLE):
    rows = []
    for label, phases in schedules:
        for param, h in zip(PHASES, phases):
            rows.append({"variable": "Soldering schedule", "option": label, "parameter": f"delay: {param}", "value": h})
    for label, h in idle:
        rows.append({"variable": "Oven switch-off", "option": label,
                     "parameter": "delay: Switch off oven after idle time", "value": h})
    return rows


def demand_rows(jobs_per_day):
    return [{"variable": "Demand", "option": f"{jobs_per_day:g} jobs per day", "parameter": "delay: Job arrival",
             "value": json.dumps({"type": "expon", "a": 0.0, "b": SHIFT_H / jobs_per_day, "c": 0.0})}]


def fixed_rows(variable, option, items):
    return [{"variable": variable, "option": option, "parameter": p, "value": v} for p, v in items]


def run(out, rows, reps, horizon=HORIZON, oven_states=True):
    req = base_request(out, oven_states)
    req["decision_variables"] += build_alternative_variables(rows, req["bindable_parameters"])
    json.dump(rows, open(os.path.join(out, "option_settings.json"), "w"), indent=2)
    req["experiment_settings"].update({"horizon": horizon, "time_unit": "hours", "replications": reps,
                                       "warm_up": 0, "confidence_level": 0.95,
                                       "seed_strategy": "common_random_numbers"})
    json.dump(req, open(os.path.join(out, "completed_decision_input.json"), "w"), indent=2)
    plan = generate_experiment_tuples(req)
    pf = os.path.join(out, "experiment_tuple_set_W.json")
    json.dump(plan, open(pf, "w"), indent=2)
    with redirect_stdout(io.StringIO()):
        execute_experiment_pipeline(MODEL, pf, output_dir=out)
    print("done", out, plan["number_of_candidates"], "candidates x", reps, flush=True)


if __name__ == "__main__":
    kind, a = sys.argv[2], sys.argv[3:]
    if kind == "main":
        jpd, reps = float(a[0]), int(a[1])
        if jpd == MODEL_JOBS_PER_DAY:
            run(f"{RESULTS}/main_n{reps}", policy_rows(), reps, oven_states=False)
        else:
            run(f"{RESULTS}/main_n{reps}", policy_rows() + demand_rows(jpd), reps)
    elif kind == "demand":
        jpd, reps = float(a[0]), int(a[1])
        run(f"{RESULTS}/sweep_demand_{jpd:g}", policy_rows() + demand_rows(jpd), reps)
    elif kind == "timeout":
        jpd, reps = float(a[0]), int(a[1])
        idle = [("Off at end of window", 1.0e9)] + [(f"Off after {h:g} h idle", h) for h in (0.1, 0.25, 0.5, 1.0, 2.0, 4.0)]
        run(f"{RESULTS}/sweep_timeout_{jpd:g}", policy_rows(SCHEDULES[:1], idle) + demand_rows(jpd), reps)
    elif kind == "hold":
        kw, jpd, reps = float(a[0]), float(a[1]), int(a[2])
        run(f"{RESULTS}/hold_{kw:g}_{jpd:g}", fixed_rows("Holding power", f"{kw:g} kW", [(p, kw) for p in HOLD_PARAMS])
            + policy_rows() + demand_rows(jpd), reps)
    elif kind == "warm":
        jpd, reps = float(a[0]), int(a[1])
        # HIPE sessions after < 2 h off use 0.47 kWh less per switch-on than cold ones (Oct-Nov fit with a
        # warm-start term): 0.74 kWh instead of 1.21 kWh; the heat-up step carries switch-on cost + holding
        h = 5 / 60
        run(f"{RESULTS}/warm_{jpd:g}", fixed_rows("Heat-up", "warm restart (5 min, 0.74 kWh)",
                                                  [("delay: Oven heat-up", h),
                                                   ("impact: Oven heat-up -> Energy (rate)", (0.74 + 1.05 * h) / h)])
            + policy_rows() + demand_rows(jpd), reps)
    elif kind == "solder":
        f, jpd, reps = float(a[0]), float(a[1]), int(a[2])
        run(f"{RESULTS}/solder_x{f:g}_{jpd:g}", fixed_rows("Soldering time", f"x{f:g}", [("delay: Reflow soldering", f"x{f}")])
            + policy_rows() + demand_rows(jpd), reps)
    elif kind == "horizon":
        jpd, reps, h = float(a[0]), int(a[1]), float(a[2])
        run(f"{RESULTS}/horizon_{h:g}h_{jpd:g}", policy_rows() + demand_rows(jpd), reps, horizon=h)
    else:
        raise SystemExit(__doc__)
