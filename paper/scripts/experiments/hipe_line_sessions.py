"""Independent check of the HIPE line model: oven sessions in the simulation vs. the HIPE data
(quantities that were not used for calibration). Reference policy, main demand, event logs of n runs.
usage: python hipe_line_sessions.py <repo_root> <reps>
"""
import io, json, os, random, sys, tempfile
from contextlib import redirect_stdout
from pathlib import Path
import numpy as np, pandas as pd
repo, reps = sys.argv[1], int(sys.argv[2])
sys.path.insert(0, os.path.join(repo, "dt_experiment_generator_mdpnml")); os.chdir(repo)
import run_mdpyspn_experiment as R
MODEL, H, T0 = "examples/hipe_soldering_line.mdpnml", 672.0, 7.0
plan = json.load(open("paper/results/main_n200/experiment_tuple_set_W.json"))
tup = next(t for t in plan["experiment_tuples"] if "demand" in t["candidate"]["candidate_name"]
           and "after 1 h idle" in t["candidate"]["candidate_name"])
ch = tup["candidate"]["changes"]
rows = []
for seed in range(1000, 1000 + reps):
    random.seed(seed); np.random.seed(seed); R.set_crn_seed(seed)
    with redirect_stdout(io.StringIO()):
        spn, _ = R.parse_mdpnml_to_mdspn_and_metadata(MODEL, place_token_overrides=ch["place_tokens"],
            transition_distribution_overrides=ch["transition_distributions"], dimension_impact_overrides=ch["dimension_impacts"])
    with tempfile.TemporaryDirectory() as d:
        run = Path(d) / "run"; run.mkdir(); R.ensure_mdpyspn_output_dirs(run)
        with R.temporary_cwd(run), redirect_stdout(io.StringIO()):
            R.simulate(spn, max_time=H, verbosity=0, protocol=False, event_log=True, Dimensions=spn.dimensions)
        log = pd.read_csv(Path(d) / "output" / "event_logs" / "event_log.csv")
    R.set_crn_seed(None)
    on = np.sort(log[log.Event == "Oven heat-up"].Time_Stamp.unique() - 10 / 60)
    off = np.sort(log[log.Event == "Oven switch-off"].Time_Stamp.unique())
    for a in on:
        b = off[off > a]
        if len(b):
            rows.append({"seed": seed, "start": a, "end": b[0]})
s = pd.DataFrame(rows)
s["dur"] = s.end - s.start
s["day"] = (s.start // 24).astype(int); s["clock_on"] = T0 + s.start % 24; s["clock_off"] = T0 + s.end % 24
per = s.groupby(["seed", "day"])
first, last, n = per.clock_on.min(), per.clock_off.max(), per.size()
out = {"session_h_q10_25_50_75_90": np.round(s.dur.quantile([.1, .25, .5, .75, .9]).values, 2).tolist(),
       "session_h_mean": round(s.dur.mean(), 2),
       "first_on_median_q25_q75": [round(first.median(), 2)] + np.round(first.quantile([.25, .75]).values, 2).tolist(),
       "last_off_median_q25_q75": [round(last.median(), 2)] + np.round(last.quantile([.25, .75]).values, 2).tolist(),
       "sessions_per_active_day_share": (n.value_counts(normalize=True).sort_index().round(3)).to_dict()}
print(json.dumps(out, indent=1))
json.dump(out, open("paper/results/analysis/session_check.json", "w"), indent=1, default=str)
