"""Tests for the MD-EM2SE extensions: place statistics, synchronized common random
numbers, structural lead time, intensity KPIs, and decision alternatives."""
import io
import random
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

import run_mdpyspn_experiment as R
from decision_alternatives import build_alternative_variables, scale_distribution
from generate_md_experiment_tuples import generate_experiment_tuples
from mdpnml_to_decision_schema import (
    compute_entity_weights,
    extract_model_interface,
    parse_mdpnml_to_mdspn_and_metadata,
)

MODELS = Path(__file__).resolve().parent / "models"
MODEL = str(MODELS / "pouch_sealing_energy.mdpnml")
HORIZON = 2000.0


def _simulate(seed, crn=True, **overrides):
    random.seed(seed)
    np.random.seed(seed)
    R.set_crn_seed(seed if crn else None)
    with redirect_stdout(io.StringIO()):
        spn, _ = R.parse_mdpnml_to_mdspn_and_metadata(MODEL, **overrides)
    with tempfile.TemporaryDirectory() as d:
        R.ensure_mdpyspn_output_dirs(Path(d))
        with R.temporary_cwd(d), redirect_stdout(io.StringIO()):
            R.simulate(spn, max_time=HORIZON, verbosity=0, protocol=False, event_log=False, Dimensions=spn.dimensions)
    R.set_crn_seed(None)
    return R.collect_simulation_state(spn, HORIZON)


def _standby(minutes):
    return {"transition_distributions": {"Enter standby": {"type": "det", "a": minutes, "b": 0.0, "c": 0.0}}}


def test_place_time_statistics_close_the_energy_balance():
    # Energy from MDPySPN's dimension accounting must equal power x time spent in each
    # sealer state, computed independently from the place statistics.
    s = _simulate(7, transition_distribution_overrides=_standby(5.0)["transition_distributions"])
    t = s["time_in_state"]
    expected = (2.5 * t["Sealer ready (hot, idle)"] + 0.6 * t["Sealer in standby"] + 4.0 * t["Sealer warming up"]
                + 4.5 * (t["Lot in sealing"] + t["Lot in rework sealing"]) + 0.2 * t["Lot in quality inspection"]) / 60
    sealer_states = ["Sealer ready (hot, idle)", "Sealer in standby", "Sealer warming up", "Lot in sealing",
                     "Lot in rework sealing"]
    assert abs(sum(t[p] for p in sealer_states) - HORIZON) < 1e-6
    assert abs(s["dimension_totals"]["Energy"] - expected) / expected < 0.01


def test_common_random_numbers_synchronize_arrivals_across_candidates():
    always = _simulate(11, transition_distribution_overrides=_standby(1e9)["transition_distributions"])
    standby = _simulate(11, transition_distribution_overrides=_standby(5.0)["transition_distributions"])
    assert always["event_counts"]["Lot release"] == standby["event_counts"]["Lot release"]
    assert always["final_marking"]["Scrapped lots"] == standby["final_marking"]["Scrapped lots"]
    assert standby["event_counts"]["Enter standby"] > 0


def test_entity_weights_are_structural():
    with redirect_stdout(io.StringIO()):
        _, metadata = parse_mdpnml_to_mdspn_and_metadata(MODEL)
    weights, sinks = compute_entity_weights(metadata)
    assert sorted(sinks) == ["Completed lots", "Scrapped lots"]
    assert set(weights) == {"Lot queue at sealer", "Lot in sealing", "Sealed lot waiting for inspection",
                            "Lot in quality inspection", "Inspection decision point", "Defective lot rework queue",
                            "Lot in rework sealing"}
    assert all(abs(w - 1.0) < 1e-9 for w in weights.values())


def test_interface_offers_intensity_kpis_and_no_perturbation_variables():
    with redirect_stdout(io.StringIO()):
        _, metadata = parse_mdpnml_to_mdspn_and_metadata(MODEL)
    interface = extract_model_interface(metadata)
    names = {k["name"] for k in interface["candidate_kpis"]}
    assert {"Energy_per_Completed lots", "Film_per_Completed lots", "Waste_per_Completed lots",
            "mean_lead_time"} <= names
    assert not any(v["variable_type"] == "dimension_impact" for v in interface["candidate_decision_variables"])
    ids = {p["id"] for p in interface["bindable_parameters"]}
    assert "impact: Sealing operation -> Energy (rate)" in ids
    assert "routing weight: Scrap defective lot" in ids
    assert "delay: Enter standby" in ids


def test_alternatives_bind_parameter_sets_and_cross_into_candidates():
    with redirect_stdout(io.StringIO()):
        _, metadata = parse_mdpnml_to_mdspn_and_metadata(MODEL)
    catalogue = extract_model_interface(metadata)["bindable_parameters"]
    rows = [
        {"variable": "Technology", "option": "Current", "parameter": "", "value": ""},
        {"variable": "Technology", "option": "New", "parameter": "delay: Sealing operation", "value": "x2"},
        {"variable": "Technology", "option": "New", "parameter": "routing weight: Scrap defective lot", "value": 0.5},
        {"variable": "Technology", "option": "New", "parameter": "impact: Sealing operation -> Film (fixed)",
         "value": 2.0},
        {"variable": "Policy", "option": "A", "parameter": "delay: Enter standby", "value": 1e9},
        {"variable": "Policy", "option": "B", "parameter": "delay: Enter standby", "value": 5},
    ]
    variables = build_alternative_variables(rows, catalogue)
    assert [v["name"] for v in variables] == ["Technology", "Policy"]
    new = variables[0]["options"][1]["changes"]
    seal = new["transition_distributions"]["Sealing operation"]
    assert seal["b"] == 22.0 and seal["c"] == 8.0
    assert new["dimension_impacts"]["Sealing operation"] == [
        {"name": "Film", "impact_type": "fixed", "impact_value": 2.0}]

    plan = generate_experiment_tuples({
        "decision_problem": {}, "evaluation": {},
        "kpis": [{"name": "k", "selected": True}],
        "decision_variables": variables,
        "experiment_settings": {"horizon": 10, "replications": 2},
    })
    assert plan["number_of_candidates"] == 4
    first = plan["experiment_tuples"][0]
    assert first["simulation_settings"]["seed_strategy"] == "common_random_numbers"
    assert first["candidate"]["changes"]["transition_distributions"]["Enter standby"]["a"] == 1e9


def test_scale_distribution_keeps_shape():
    tri = {"type": "triang", "a": 0.375, "b": 11.0, "c": 4.0}
    assert scale_distribution(tri, 1.5) == {"type": "triang", "a": 0.375, "b": 16.5, "c": 6.0}
    exp = {"type": "expon", "a": 0.0, "b": 18.0, "c": 0.0}
    assert scale_distribution(exp, 0.5)["b"] == 9.0


def test_kpi_extraction_for_new_aggregations():
    parsed = {"horizon": 100.0, "final_marking": {"Done": 10, "Scrap": 0},
              "time_average_marking": {"Q": 2.0, "S": 1.0}, "dimension_totals": {"Energy": 50.0, "Film": 5.0}}
    assert R.extract_kpi_value(parsed, {"source": "Energy", "aggregation": "dimension_per_output",
                                        "per_output": "Done"}) == 5.0
    composite = {"source": "Energy", "aggregation": "dimension_per_output", "per_output": "Done",
                 "weights": {"Energy": 0.5, "Film": 2.0}}
    assert R.extract_kpi_value(parsed, composite) == 3.5
    flow = {"source": "x", "aggregation": "flow_time", "wip_weights": {"Q": 1.0, "S": 1.0},
            "exit_places": ["Done", "Scrap"]}
    assert R.extract_kpi_value(parsed, flow) == 30.0


def test_entity_weights_with_read_only_calendar_place():
    # order release gated by a shift calendar (consumes and returns the 'Shift active' token)
    model = str(MODELS / "heat_sealing_rework_shift.mdpnml")
    with redirect_stdout(io.StringIO()):
        _, md = parse_mdpnml_to_mdspn_and_metadata(model)
    weights, sinks = compute_entity_weights(md)
    assert weights is not None
    assert "Shift active" not in weights and "Shift over" not in weights
    assert weights.get("New customer order queue") == 1.0
    assert sorted(sinks) == ["Completed customer orders", "Scrapped defective batches"]
