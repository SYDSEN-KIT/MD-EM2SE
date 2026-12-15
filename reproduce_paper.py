"""Re-run the main experiment of the case study in the paper and check the result.

The script takes the MDPNML model in examples/ and the decision-maker input stored in
paper_results/completed_decision_input.json, runs the whole MD-EM2SE chain
(A_MD -> M_MD + Gamma_MD -> I_req,MD -> I -> W_MD -> Y_MD -> D*) and compares the ranking with
paper_results/candidate_ranking.csv (Table III of the paper).

    python reproduce_paper.py              # full run: 9 candidates x 200 replications, about 25 minutes
    python reproduce_paper.py --reps 3     # quick test of the setup, no comparison
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "dt_experiment_generator_mdpnml"))

from mdpnml_to_decision_schema import run_pipeline  # noqa: E402
from generate_md_experiment_tuples import generate_experiment_tuples  # noqa: E402
from run_mdpyspn_experiment import execute_experiment_pipeline  # noqa: E402

MDPNML_FILE = ROOT / "examples" / "hipe_soldering_line.mdpnml"
PAPER_DIR = ROOT / "paper_results"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reps", type=int, default=None,
                        help="replications per candidate (default: 200, as in the paper)")
    parser.add_argument("--out", default="runs/paper_reproduction",
                        help="output folder (default: runs/paper_reproduction)")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # Steps A_MD -> M_MD + Gamma_MD -> I_req,MD: parse the model, build the model summary
    # and the decision-input requirements.
    run_pipeline(str(MDPNML_FILE), output_dir=str(out))

    # Step I: the decision-maker input used in the paper (2 KPIs with weights, 2 decision variables
    # with 3 options each, and further KPIs with weight 0 that are only reported).
    with open(PAPER_DIR / "completed_decision_input.json", encoding="utf-8") as f:
        decision_input = json.load(f)
    paper_reps = decision_input["experiment_settings"]["replications"]
    if args.reps is not None:
        decision_input["experiment_settings"]["replications"] = args.reps
    with open(out / "completed_decision_input.json", "w", encoding="utf-8") as f:
        json.dump(decision_input, f, indent=2)

    # Step I -> W_MD: experiment tuples.
    plan = generate_experiment_tuples(decision_input)
    plan_path = out / "experiment_tuple_set_W.json"
    with open(plan_path, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)
    print(f"\n{plan['number_of_candidates']} candidates x "
          f"{plan['number_of_replications_per_candidate']} replications = "
          f"{plan['total_simulation_runs']} simulation runs")

    # Steps W_MD -> Y_MD -> D*: run MDPySPN, aggregate, rank.
    _, _, ranked = execute_experiment_pipeline(str(MDPNML_FILE), str(plan_path), output_dir=str(out))

    print("\nRanked candidate set D*:")
    for _, row in ranked.iterrows():
        print(f"  {row['rank']}. {row['candidate_name']}: "
              f"CO2 per job {row['CO2_per_job_mean']:.3f} +/- {row['CO2_per_job_ci_half_width']:.3f} kg, "
              f"time in the line {row['Lead_time_mean']:.2f} +/- {row['Lead_time_ci_half_width']:.2f} h, "
              f"score {row['weighted_score']:.3f}")
    print(f"\nResults written to {out}/")

    if decision_input["experiment_settings"]["replications"] != paper_reps:
        print("Different number of replications than in the paper, so no comparison.")
        return 0

    paper = pd.read_csv(PAPER_DIR / "candidate_ranking.csv")
    same_order = list(paper["candidate_id"]) == list(ranked["candidate_id"])
    numeric = [c for c in paper.columns if c in ranked.columns and pd.api.types.is_numeric_dtype(paper[c])]
    diff = (paper[numeric] - ranked[numeric]).abs().max().max()
    print(f"Same ranking as the paper: {same_order}; largest difference in any number: {diff:.3g}")
    return 0 if same_order and diff < 1e-9 else 1


if __name__ == "__main__":
    sys.exit(main())
