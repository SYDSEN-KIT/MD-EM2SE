import os
import sys
import json
import random
import tempfile
from pathlib import Path
from contextlib import contextmanager, redirect_stdout
import io

import numpy as np
import pandas as pd


# ------------------------------------------------------------
# Automatically find the folder that contains MDPySPN "components"
# ------------------------------------------------------------

CURRENT_DIR = Path(__file__).resolve().parent

candidate_paths = [
    CURRENT_DIR,
    CURRENT_DIR.parent,
    CURRENT_DIR.parent / "MDPySPN",
    CURRENT_DIR.parent.parent,
    CURRENT_DIR.parent.parent / "MDPySPN",
]

components_path_found = None

for path in candidate_paths:
    if (path / "components").exists():
        components_path_found = path
        sys.path.insert(0, str(path))
        break

if components_path_found is None:
    print("Could not find a folder containing MDPySPN 'components'.")
    print("Checked these paths:")
    for path in candidate_paths:
        print(" -", path)
    raise ModuleNotFoundError("No module named 'components'")

print("Using MDPySPN path:", components_path_found)

from components.spn import is_time_dimension
from components.spn_simulate import simulate, set_crn_seed
from mdpnml_to_decision_schema import parse_mdpnml_to_mdspn_and_metadata


# ------------------------------------------------------------
# Basic helpers
# ------------------------------------------------------------

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_csv(df, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)




def ensure_mdpyspn_output_dirs(reference_cwd=None):
    """Create the output folders MDPySPN writes to (../output relative to the working directory).

    MDPySPN fails if they do not exist. They are also created next to the project folder, because Streamlit on
    Windows sometimes keeps the project folder as working directory.
    """
    if reference_cwd is None:
        reference_cwd = Path.cwd()
    reference_cwd = Path(reference_cwd).resolve()

    output_root = (reference_cwd / "../output").resolve()
    for subdir in ["protocols", "event_logs", "KPI", "models"]:
        (output_root / subdir).mkdir(parents=True, exist_ok=True)

    return output_root


@contextmanager
def temporary_cwd(path):
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


# ------------------------------------------------------------
# Direct extraction from the simulated MDPySPN object
# ------------------------------------------------------------

def collect_simulation_state(spn_model, horizon):
    """Read the results of one run from the simulated MDPySPN object.

    MDPySPN keeps them in the object: transition.n_times_fired, place.n_tokens, place.max_tokens,
    place.time_non_empty, place.total_tokens, transition.dimension_table and spn.get_dimension_value(...).
    """
    if horizon is None or float(horizon) <= 0:
        horizon = getattr(spn_model, "simulation_time", 0) or 1.0

    horizon = float(horizon)

    event_counts = {
        transition.label: int(getattr(transition, "n_times_fired", 0) or 0)
        for transition in getattr(spn_model, "transitions", [])
    }

    final_marking = {
        place.label: int(len(getattr(place, "tokens", [])))
        for place in getattr(spn_model, "places", [])
    }

    max_tokens = {
        place.label: int(getattr(place, "max_tokens", 0) or 0)
        for place in getattr(spn_model, "places", [])
    }

    time_in_state = {
        place.label: float(getattr(place, "time_non_empty", 0.0) or 0.0)
        for place in getattr(spn_model, "places", [])
    }

    time_average_marking = {
        place.label: float(getattr(place, "total_tokens", 0.0) or 0.0) / horizon
        for place in getattr(spn_model, "places", [])
    }

    dimension_totals = {}
    dimensions = getattr(spn_model, "executable_dimensions", None) or getattr(spn_model, "dimensions", []) or []

    for dimension in dimensions:
        if dimension is None or is_time_dimension(dimension):
            continue
        try:
            value = spn_model.get_dimension_value(dimension)
        except Exception:
            value = None
        if value is not None:
            dimension_totals[dimension] = float(value)

    # Fallback: sum transition.dimension_table if get_dimension_value did not expose a dimension.
    for transition in getattr(spn_model, "transitions", []):
        for dimension, value in getattr(transition, "dimension_table", {}).items():
            if dimension is None or is_time_dimension(dimension):
                continue
            dimension_totals.setdefault(dimension, 0.0)
            if dimension not in dimensions:
                dimension_totals[dimension] += float(value or 0.0)

    return {
        "horizon": horizon,
        "event_counts": event_counts,
        "final_marking": final_marking,
        "max_tokens": max_tokens,
        "time_in_state": time_in_state,
        "time_average_marking": time_average_marking,
        "dimension_totals": dimension_totals,
    }


# ------------------------------------------------------------
# KPI extraction
# ------------------------------------------------------------

def extract_kpi_value(parsed_output, kpi):
    source = kpi["source"]
    aggregation = kpi["aggregation"]

    if aggregation == "event_count":
        return parsed_output["event_counts"].get(source, 0)

    if aggregation == "final_marking":
        return parsed_output["final_marking"].get(source, 0)

    if aggregation == "max_tokens":
        return parsed_output["max_tokens"].get(source, 0)

    if aggregation == "time_in_state":
        return parsed_output["time_in_state"].get(source, 0.0)

    if aggregation == "time_average_marking":
        return parsed_output["time_average_marking"].get(source, 0.0)

    if aggregation == "dimension_total":
        return parsed_output.get("dimension_totals", {}).get(source, np.nan)

    if aggregation == "dimension_per_output":
        # Intensity KPI: dimension total(s) per unit of output, e.g. kWh per
        # completed lot. "weights" combines several dimensions into one
        # indicator (e.g. CO2e = 0.363 * Energy + 2.0 * Film); without it the
        # KPI is the single dimension named in "source".
        totals = parsed_output.get("dimension_totals", {})
        weights = kpi.get("weights") or {source: 1.0}
        numerator = sum(float(factor) * totals.get(dimension, 0.0) for dimension, factor in weights.items())
        output = parsed_output["final_marking"].get(kpi["per_output"], 0)
        return numerator / output if output > 0 else np.nan

    if aggregation == "flow_time":
        # Mean time an entity spends in the system, by Little's law:
        # average work-in-progress / exit rate.
        wip_weights = kpi.get("wip_weights") or {place: 1.0 for place in kpi["wip_places"]}
        wip = sum(float(weight) * parsed_output["time_average_marking"].get(place, 0.0)
                  for place, weight in wip_weights.items())
        exits = sum(parsed_output["final_marking"].get(place, 0) for place in kpi["exit_places"])
        horizon = parsed_output.get("horizon") or 1.0
        return wip / (exits / horizon) if exits > 0 else np.nan

    raise ValueError(f"Unsupported KPI aggregation: {aggregation}")


# ------------------------------------------------------------
# Simulation execution
# ------------------------------------------------------------

def run_single_replication(mdpnml_file, tuple_item, seed):
    random.seed(seed)
    np.random.seed(seed)
    # Common random numbers: each transition has its own random stream, so all candidates get the same
    # arrivals, processing times and inspection outcomes.
    if tuple_item["simulation_settings"].get("seed_strategy", "common_random_numbers") == "common_random_numbers":
        set_crn_seed(seed)
    else:
        set_crn_seed(None)

    horizon = tuple_item["simulation_settings"]["horizon"]
    time_unit = tuple_item["simulation_settings"].get("time_unit")
    candidate = tuple_item["candidate"]
    changes = candidate.get("changes", {})

    place_token_overrides = changes.get("place_tokens", {})
    transition_distribution_overrides = changes.get("transition_distributions", {})
    dimension_impact_overrides = changes.get("dimension_impacts", {})

    spn_model, _ = parse_mdpnml_to_mdspn_and_metadata(
        mdpnml_file,
        place_token_overrides=place_token_overrides,
        transition_distribution_overrides=transition_distribution_overrides,
        dimension_impact_overrides=dimension_impact_overrides,
    )

    if spn_model is None:
        raise RuntimeError(
            "MDPySPN model could not be created because the 'components' package was not found."
        )

    dimensions = getattr(spn_model, "executable_dimensions", None) or getattr(spn_model, "dimensions", None)

    # MDPySPN writes its protocol, event log and KPI files to ../output. Each replication runs in its own
    # temporary folder, so these files do not end up in the project or overwrite each other.
    ensure_mdpyspn_output_dirs(Path.cwd())

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_dir = Path(temp_dir)
        run_dir = temp_dir / "run"
        run_dir.mkdir(parents=True, exist_ok=True)
        ensure_mdpyspn_output_dirs(run_dir)

        # The simulation output is not printed; the results are read from spn_model afterwards.
        with temporary_cwd(run_dir):
            ensure_mdpyspn_output_dirs(Path.cwd())
            with redirect_stdout(io.StringIO()):
                simulate(
                    spn_model,
                    max_time=horizon,
                    time_unit=time_unit,
                    verbosity=0,
                    protocol=False,
                    event_log=True,
                    Dimensions=dimensions,
                )

    parsed_output = collect_simulation_state(spn_model, horizon)

    result = {
        "tuple_id": tuple_item["tuple_id"],
        "candidate_id": candidate["candidate_id"],
        "candidate_name": candidate["candidate_name"],
        "seed": seed,
        "horizon": horizon,
    }

    for kpi in tuple_item["kpis"]:
        result[kpi["name"]] = extract_kpi_value(parsed_output, kpi)

    return result


def run_experiment_plan(mdpnml_file, experiment_plan):
    all_results = []

    for tuple_item in experiment_plan["experiment_tuples"]:
        candidate_name = tuple_item["candidate"]["candidate_name"]
        candidate_id = tuple_item["candidate"]["candidate_id"]
        seeds = tuple_item["simulation_settings"]["seeds"]

        print(f"\nRunning candidate: {candidate_id} | {candidate_name}")
        print(f"Replications: {len(seeds)}")

        for rep_idx, seed in enumerate(seeds, start=1):
            result = run_single_replication(
                mdpnml_file=mdpnml_file,
                tuple_item=tuple_item,
                seed=seed,
            )
            result["replication"] = rep_idx
            all_results.append(result)

            if rep_idx % 10 == 0:
                print(f"  completed {rep_idx}/{len(seeds)} replications")

    return pd.DataFrame(all_results)


# ------------------------------------------------------------
# Aggregation and ranking
# ------------------------------------------------------------

def compute_confidence_half_width(values, confidence_level=0.95):
    values = pd.Series(values).dropna()

    n = len(values)
    if n <= 1:
        return 0.0

    std = values.std(ddof=1)
    z = 1.96 if confidence_level == 0.95 else 1.96
    return z * std / np.sqrt(n)


def summarize_results(replication_df, experiment_plan):
    if replication_df.empty:
        return pd.DataFrame()

    selected_kpis = experiment_plan["experiment_tuples"][0]["kpis"]
    confidence_level = experiment_plan["experiment_tuples"][0]["simulation_settings"]["confidence_level"]

    groupby_cols = ["tuple_id", "candidate_id", "candidate_name"]
    missing_cols = [col for col in groupby_cols if col not in replication_df.columns]
    if missing_cols:
        raise ValueError(f"replication_df is missing required grouping columns: {missing_cols}")

    summary_rows = []

    for group_values, group in replication_df.groupby(groupby_cols, sort=False):
        tuple_id, candidate_id, candidate_name = group_values

        row = {
            "tuple_id": tuple_id,
            "candidate_id": candidate_id,
            "candidate_name": candidate_name,
            "replications": len(group),
        }

        for kpi in selected_kpis:
            kpi_name = kpi["name"]

            if kpi_name not in group.columns:
                row[f"{kpi_name}_mean"] = np.nan
                row[f"{kpi_name}_median"] = np.nan
                row[f"{kpi_name}_std"] = np.nan
                row[f"{kpi_name}_ci_half_width"] = np.nan
                continue

            values = pd.to_numeric(group[kpi_name], errors="coerce")

            row[f"{kpi_name}_mean"] = values.mean()
            row[f"{kpi_name}_median"] = values.median()
            row[f"{kpi_name}_std"] = values.std(ddof=1)
            row[f"{kpi_name}_ci_half_width"] = compute_confidence_half_width(
                values,
                confidence_level=confidence_level,
            )

        summary_rows.append(row)

    return pd.DataFrame(summary_rows)


def rank_candidates(summary_df, experiment_plan):
    selected_kpis = experiment_plan["experiment_tuples"][0]["kpis"]
    evaluation = experiment_plan["experiment_tuples"][0].get("evaluation", {})
    normalize_kpis = evaluation.get("normalize_kpis", True)

    ranked_df = summary_df.copy()
    ranked_df["weighted_score"] = 0.0

    total_weight = sum(kpi.get("weight", 0.0) for kpi in selected_kpis)

    if total_weight == 0:
        raise ValueError("Total KPI weight is 0. Cannot rank candidates.")

    for kpi in selected_kpis:
        kpi_name = kpi["name"]
        direction = kpi["direction"]
        weight = kpi["weight"] / total_weight
        col = f"{kpi_name}_mean"

        if col not in ranked_df.columns:
            continue

        values = pd.to_numeric(ranked_df[col], errors="coerce")

        if normalize_kpis:
            min_value = values.min()
            max_value = values.max()

            if pd.isna(min_value) or pd.isna(max_value) or max_value == min_value:
                normalized = pd.Series([1.0] * len(ranked_df), index=ranked_df.index)
            else:
                if direction == "maximize":
                    normalized = (values - min_value) / (max_value - min_value)
                elif direction == "minimize":
                    normalized = (max_value - values) / (max_value - min_value)
                else:
                    normalized = pd.Series([0.0] * len(ranked_df), index=ranked_df.index)
        else:
            if direction == "maximize":
                normalized = values.fillna(0.0)
            elif direction == "minimize":
                normalized = -values.fillna(0.0)
            else:
                normalized = pd.Series([0.0] * len(ranked_df), index=ranked_df.index)

        ranked_df[f"{kpi_name}_normalized"] = normalized
        ranked_df["weighted_score"] += weight * normalized

    sort_cols = ["weighted_score"]
    ascending = [False]

    if "candidate_id" in ranked_df.columns:
        sort_cols.append("candidate_id")
        ascending.append(True)

    ranked_df = ranked_df.sort_values(sort_cols, ascending=ascending).reset_index(drop=True)
    ranked_df["rank"] = range(1, len(ranked_df) + 1)

    leading_cols = [
        col for col in ["rank", "tuple_id", "candidate_id", "candidate_name", "replications", "weighted_score"]
        if col in ranked_df.columns
    ]
    other_cols = [col for col in ranked_df.columns if col not in leading_cols]
    return ranked_df[leading_cols + other_cols]


# ------------------------------------------------------------
# Main entry point
# ------------------------------------------------------------

def execute_experiment_pipeline(mdpnml_file, experiment_plan_file, output_dir="output"):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    experiment_plan = load_json(experiment_plan_file)

    replication_df = run_experiment_plan(
        mdpnml_file=mdpnml_file,
        experiment_plan=experiment_plan,
    )

    summary_df = summarize_results(replication_df, experiment_plan)
    ranked_df = rank_candidates(summary_df, experiment_plan)

    save_csv(replication_df, output_dir / "replication_results.csv")
    save_csv(summary_df, output_dir / "candidate_summary.csv")
    save_csv(ranked_df, output_dir / "candidate_ranking.csv")

    return replication_df, summary_df, ranked_df


if __name__ == "__main__":
    MDPNML_FILE = "examples/heatSeal_multi.mdpnml"
    EXPERIMENT_PLAN_FILE = "output/experiment_tuple_set_W.json"
    OUTPUT_DIR = Path("output")

    replication_df, summary_df, ranked_df = execute_experiment_pipeline(
        mdpnml_file=MDPNML_FILE,
        experiment_plan_file=EXPERIMENT_PLAN_FILE,
        output_dir=OUTPUT_DIR,
    )

    print("\nExperiment execution completed.")
    print(f"Saved replication results to: {OUTPUT_DIR / 'replication_results.csv'}")
    print(f"Saved candidate summary to: {OUTPUT_DIR / 'candidate_summary.csv'}")
    print(f"Saved candidate ranking to: {OUTPUT_DIR / 'candidate_ranking.csv'}")

    print("\nCandidate ranking:")
    display_cols = [col for col in ["rank", "candidate_id", "candidate_name", "weighted_score"] if col in ranked_df.columns]
    print(ranked_df[display_cols])
