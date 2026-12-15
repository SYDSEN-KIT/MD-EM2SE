import json
from pathlib import Path

import pandas as pd
import streamlit as st

from mdpnml_to_decision_schema import run_pipeline
from generate_md_experiment_tuples import generate_experiment_tuples
from decision_alternatives import build_alternative_variables
from run_mdpyspn_experiment import execute_experiment_pipeline
from components.spn_visualization import build_spn_digraph


# ============================================================
# Page configuration
# ============================================================

st.set_page_config(
    page_title="DT Experiment Generator",
    page_icon="🏭",
    layout="wide"
)


# ============================================================
# Visual configuration
# ============================================================

KIT_GREEN = "#009682"
KIT_GREEN_DARK = "#00796B"
KIT_BLUE = "#4664AA"
KIT_BLACK = "#000000"
KIT_DARK = "#1F2933"
KIT_GRAY = "#F3F5F4"
KIT_LIGHT_GREEN = "#E6F4F1"

ASSETS_DIR = Path("assets")
KIT_LOGO_PATH = ASSETS_DIR / "kit_logo.png"
GROUP_LOGO_PATH = ASSETS_DIR / "research_group_logo.png"


def apply_kit_style():
    st.markdown(
        f"""
        <style>
        .stApp {{
            background: linear-gradient(180deg, #ffffff 0%, {KIT_GRAY} 100%);
            color: {KIT_DARK};
        }}

        .app-header {{
            background: white;
            border-left: 8px solid {KIT_GREEN};
            border-radius: 18px;
            padding: 1.2rem 1.5rem;
            margin-bottom: 1.2rem;
            box-shadow: 0 4px 18px rgba(0, 0, 0, 0.06);
        }}

        .app-title {{
            font-size: 2.1rem;
            font-weight: 750;
            color: {KIT_BLACK};
            margin-bottom: 0.2rem;
        }}

        .app-subtitle {{
            font-size: 1.02rem;
            color: #4B5563;
            line-height: 1.5;
            margin-bottom: 0;
        }}

        .logo-card {{
            background: white;
            border: 1px dashed #CBD5D1;
            border-radius: 16px;
            height: 92px;
            display: flex;
            align-items: center;
            justify-content: center;
            text-align: center;
            color: #6B7280;
            font-size: 0.88rem;
            padding: 0.8rem;
        }}

        div[data-testid="stExpander"] {{
            background: white;
            border-radius: 14px;
            border: 1px solid #E5E7EB;
        }}

        div[data-testid="stMetric"] {{
            background: white;
            border-radius: 14px;
            padding: 0.8rem;
            border: 1px solid #E5E7EB;
            box-shadow: 0 2px 10px rgba(0, 0, 0, 0.03);
        }}

        .stButton > button {{
            background-color: {KIT_GREEN};
            color: white;
            border: none;
            border-radius: 10px;
            padding: 0.55rem 1rem;
            font-weight: 650;
        }}

        .stButton > button:hover {{
            background-color: {KIT_GREEN_DARK};
            color: white;
            border: none;
        }}

        .stDownloadButton > button {{
            background-color: white;
            color: {KIT_GREEN_DARK};
            border: 1px solid {KIT_GREEN};
            border-radius: 10px;
            font-weight: 650;
        }}

        .stDownloadButton > button:hover {{
            background-color: {KIT_LIGHT_GREEN};
            color: {KIT_GREEN_DARK};
            border: 1px solid {KIT_GREEN};
        }}

        div[role="radiogroup"] label {{
            background: white;
            border: 1px solid #D1D5DB;
            border-radius: 999px;
            padding: 0.35rem 0.8rem;
            margin-right: 0.25rem;
        }}

        div[role="radiogroup"] label:hover {{
            border-color: {KIT_GREEN};
            background: {KIT_LIGHT_GREEN};
        }}

        section[data-testid="stFileUploader"] {{
            background: white;
            border-radius: 16px;
            padding: 1rem;
            border: 1px solid #E5E7EB;
        }}

        div[data-testid="stVerticalBlockBorderWrapper"] {{
            border-radius: 16px;
            border-color: #E5E7EB;
            box-shadow: 0 2px 12px rgba(0, 0, 0, 0.03);
            background: white;
        }}

        h1, h2, h3 {{
            color: {KIT_BLACK};
        }}

        hr {{
            border-color: #D1D5DB;
        }}
        </style>
        """,
        unsafe_allow_html=True
    )


def show_logo_or_placeholder(path, placeholder_text):
    if path.exists():
        st.image(str(path), use_container_width=True)
    else:
        st.markdown(
            f"""
            <div class="logo-card">
                {placeholder_text}<br>
                <span style="font-size:0.75rem;">
                    Add file:<br><code>{path}</code>
                </span>
            </div>
            """,
            unsafe_allow_html=True
        )


def show_app_header():
    col_logo_1, col_title, col_logo_2 = st.columns([1.15, 4.5, 1.15])

    with col_logo_1:
        show_logo_or_placeholder(
            KIT_LOGO_PATH,
            "KIT logo placeholder"
        )

    with col_title:
        st.markdown(
            """
            <div class="app-header">
                <div class="app-title">Model-Guided Simulation Experiment Generator</div>
                <p class="app-subtitle">
                    From MDPNML-based multidimensional stochastic Petri net models to decision-input requirements,
                    executable MDPySPN experiments, and ranked simulation results.
                </p>
            </div>
            """,
            unsafe_allow_html=True
        )

    with col_logo_2:
        show_logo_or_placeholder(
            GROUP_LOGO_PATH,
            "Research group logo placeholder"
        )


# ============================================================
# Helper functions
# ============================================================

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(data, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def show_supported_mdpnml_profile():
    with st.expander("Supported MDPNML / MDPySPN Profile", expanded=False):
        st.markdown(
            """
            This branch supports MDPNML files that describe executable multidimensional stochastic Petri nets for MDPySPN.

            The uploaded MDPNML file should contain:

            - Places with readable names and initial markings.
            - Transitions with readable names.
            - Timed transitions marked with `type="T"`.
            - Immediate transitions marked with `type="I"`.
            - Stochastic distributions for timed transitions.
            - Weights for probabilistic immediate transitions, where relevant.
            - Arcs that can be classified as input, output, or inhibitor arcs.
            - Meaningful labels or annotations that help identify KPIs, resources, states, events, and decision variables.

            The tool can parse the multidimensional Petri net structure from the MDPNML file, but meaningful decision-support input generation requires semantic information.
            If labels are too generic, such as `p1`, `p2`, or `t1`, the tool may require manual classification of model elements.
            """
        )


def show_validation_report(report):
    status = report.get("status", "unknown")

    if status == "supported":
        st.success("MDPNML / MDPySPN profile status: supported")
    elif status == "supported_with_warnings":
        st.warning("MDPNML / MDPySPN profile status: supported with warnings")
    else:
        st.error("MDPNML / MDPySPN profile status: not supported")

    summary = report.get("summary", {})

    if summary:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Places", summary.get("number_of_places", 0))
        c2.metric("Transitions", summary.get("number_of_transitions", 0))
        c3.metric("Arcs", summary.get("number_of_arcs", 0))
        c4.metric("Stochastic parameters", summary.get("number_of_stochastic_parameters", 0))

        c5, c6 = st.columns(2)
        c5.metric("Candidate KPIs", summary.get("number_of_candidate_kpis", 0))
        c6.metric("Candidate decision variables", summary.get("number_of_candidate_decision_variables", 0))

    errors = report.get("errors", [])
    warnings = report.get("warnings", [])

    if errors:
        st.subheader("Errors")
        for error in errors:
            st.error(error)

    if warnings:
        st.subheader("Warnings")
        for warning in warnings:
            st.warning(warning)


def show_candidate_kpis(model_interface):
    kpis = model_interface.get("candidate_kpis", [])

    if not kpis:
        st.info("No candidate KPIs detected.")
        return

    st.subheader("Candidate KPIs")

    for kpi in kpis:
        with st.container(border=True):
            st.markdown(f"**{kpi['name']}**")
            st.write(f"Source: `{kpi['source']}`")
            st.write(f"Aggregation: `{kpi['suggested_aggregation']}`")
            st.write(f"Suggested direction: `{kpi['suggested_direction']}`")
            st.caption(kpi.get("reason", ""))


def show_candidate_decision_variables(model_interface):
    variables = model_interface.get("candidate_decision_variables", [])

    if not variables:
        st.info("No candidate decision variables detected.")
        return

    st.subheader("Candidate Decision Variables")

    for var in variables:
        with st.container(border=True):
            st.markdown(f"**{var['name']}**")
            st.write(f"Source: `{var['source']}`")
            st.write(f"Variable type: `{var['variable_type']}`")

            if "suggested_values" in var:
                st.write(f"Suggested values: `{var['suggested_values']}`")

            if "current_distribution" in var:
                st.write("Current distribution:")
                st.json(var["current_distribution"])

            st.caption(var.get("reason", ""))


# ============================================================
# Petri net visualization
# ============================================================

def show_petri_net_view(spn_model):
    st.header("Process Flow View")

    st.markdown(
        """
        Live MDPySPN Petri net visualization (MDPySPN's own renderer) showing the
        model's initial state: places as circles with their starting token count,
        transitions as boxes striped by which dimensions they touch, and per-transition
        dimension tables.
        """
    )

    digraph = build_spn_digraph(spn_model)

    st.graphviz_chart(digraph.source, use_container_width=True)

    with st.expander("Graphviz DOT source"):
        st.code(digraph.source, language="dot")


# ============================================================
# Experiment form
# ============================================================

def run_model_as_is(candidate_kpis, pnml_path, work_dir, active):
    """Simulate the uploaded model without any change and report all suggested KPIs.

    Needs no KPI choice, weights, or decision options: there is only one candidate (the model as it is),
    so nothing is ranked. Useful to check the model before comparing options.
    """
    with st.container(border=True):
        st.subheader("Run the model as it is")
        st.markdown(
            "Simulate the uploaded model without changes and see all suggested KPIs. "
            "You do not need to choose KPIs, weights, or decision options. "
            "Use this to check that the model behaves as expected before you compare options."
        )

        col1, col2, col3 = st.columns(3)
        horizon = col1.number_input("Simulation horizon", min_value=1.0, value=168.0, step=1.0,
                                    key="as_is_horizon")
        time_unit = col2.selectbox("Time unit", options=["hours", "minutes", "days"], index=0,
                                   key="as_is_time_unit")
        replications = col3.number_input("Replications", min_value=1, value=10, step=1,
                                         key="as_is_replications")

        if not st.button("Run the model as it is", key="as_is_run"):
            return

    if not candidate_kpis:
        st.error("The model has no suggested KPIs to report.")
        return

    # Every suggested KPI is reported. The weights only satisfy the ranking step: with one candidate,
    # they do not change any result.
    kpis = [dict(kpi, selected=True, weight=1.0) for kpi in candidate_kpis]

    completed_input = {
        "decision_problem": {
            "name": "model_as_is",
            "description": "The uploaded model simulated without changes.",
            "goal": "evaluate_model_as_is",
            "objective_type": "weighted_kpi"
        },
        "kpis": kpis,
        "decision_variables": [],
        "constraints": [],
        "experiment_settings": {
            "horizon": horizon,
            "time_unit": time_unit,
            "warm_up": 0.0,
            "replications": int(replications),
            "confidence_level": 0.95,
            "seed_strategy": "common_random_numbers"
        },
        "evaluation": {"ranking_method": "weighted_score", "normalize_kpis": True}
    }

    out_dir = Path(work_dir) / "model_as_is"
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        save_json(completed_input, out_dir / "completed_decision_input.json")
        experiment_plan = generate_experiment_tuples(completed_input)
        plan_path = out_dir / "experiment_tuple_set_W.json"
        save_json(experiment_plan, plan_path)

        with st.spinner(f"Running the model {int(replications)} times..."):
            replication_df, summary_df, ranked_df = execute_experiment_pipeline(
                mdpnml_file=str(pnml_path),
                experiment_plan_file=str(plan_path),
                output_dir=str(out_dir)
            )
    except Exception as e:
        st.error(f"Running the model failed: {e}")
        return

    active["results"] = {
        "as_is": True,
        "completed_input": completed_input,
        "experiment_plan": experiment_plan,
        "replication_df": replication_df,
        "summary_df": summary_df,
        "ranked_df": ranked_df,
    }


def build_experiment_form(decision_schema, pnml_path, work_dir, active):
    st.header("Run MDPySPN Simulation Experiment")

    candidate_kpis = decision_schema.get("kpis", [])
    candidate_variables = decision_schema.get("decision_variables", [])

    c1, c2 = st.columns(2)
    c1.metric("Detected candidate KPIs", len(candidate_kpis))
    c2.metric("Detected candidate decision variables", len(candidate_variables))

    st.markdown(
        """
        Configure only the parts that are relevant for this experiment.
        The tool will internally create the completed decision-maker input, generate the experiment tuple set `W`,
        run MDPySPN, and rank the candidate configurations.
        """
    )

    run_model_as_is(candidate_kpis, pnml_path, work_dir, active)

    st.subheader("Compare decision options")

    with st.form("experiment_configuration_form"):

        # ========================================================
        # KPI selection
        # ========================================================

        selected_kpis = []

        if candidate_kpis:
            with st.expander(f"Select KPIs ({len(candidate_kpis)} detected)", expanded=False):
                st.markdown(
                    """
                    Select the performance indicators used to compare the candidate configurations.
                    The weights define the relative importance of the selected KPIs.
                    """
                )

                for idx, kpi in enumerate(candidate_kpis):
                    with st.container(border=True):
                        col1, col2, col3 = st.columns([3, 1.4, 1])

                        default_direction = kpi.get("direction", "maximize")
                        direction_options = ["maximize", "minimize", "context-dependent"]

                        if default_direction not in direction_options:
                            default_direction = "context-dependent"

                        default_selected = (
                            default_direction in ["maximize", "minimize"]
                            and idx < 3
                        )

                        selected = col1.checkbox(
                            label=kpi["name"],
                            value=default_selected,
                            key=f"kpi_selected_{idx}"
                        )

                        direction = col2.selectbox(
                            "Direction",
                            options=direction_options,
                            index=direction_options.index(default_direction),
                            key=f"kpi_direction_{idx}"
                        )

                        default_weight = 0.0
                        if default_selected and default_direction != "context-dependent":
                            default_weight = round(1.0 / min(3, len(candidate_kpis)), 3)

                        weight = col3.number_input(
                            "Weight",
                            min_value=0.0,
                            max_value=1.0,
                            value=float(default_weight),
                            step=0.05,
                            key=f"kpi_weight_{idx}"
                        )

                        st.caption(kpi.get("reason", ""))

                        if selected:
                            selected_kpis.append({
                                **{key: kpi[key] for key in ("per_output", "weights", "wip_weights", "exit_places")
                                   if key in kpi},
                                "name": kpi["name"],
                                "source": kpi["source"],
                                "source_type": kpi["source_type"],
                                "aggregation": kpi["aggregation"],
                                "direction": direction,
                                "weight": weight,
                                "selected": True
                            })

            # Composite indicator, e.g. CO2e per completed unit from Energy and material
            # dimensions with conversion factors chosen by the decision-maker.
            intensity_kpis = [kpi for kpi in candidate_kpis if kpi.get("aggregation") == "dimension_per_output"]
            if intensity_kpis:
                with st.expander("Composite indicator (optional)", expanded=False):
                    st.caption(
                        "Combine dimensions into one indicator per unit of output, e.g. "
                        "CO2e = 0.363 x Energy (grid factor) + 2.0 x Film (material footprint)."
                    )
                    dimension_names = sorted({kpi["source"] for kpi in intensity_kpis})
                    output_names = sorted({kpi["per_output"] for kpi in intensity_kpis})
                    cc1, cc2, cc3 = st.columns([2, 2, 1])
                    composite_name = cc1.text_input("Indicator name", value="", key="composite_name")
                    composite_output = cc2.selectbox("Per unit of", options=output_names, key="composite_output")
                    composite_weight = cc3.number_input("Weight", min_value=0.0, max_value=1.0, value=0.0,
                                                        step=0.05, key="composite_weight")
                    factor_columns = st.columns(len(dimension_names))
                    factors = {
                        name: factor_columns[i].number_input(f"Factor for {name}", value=0.0, step=0.01,
                                                             format="%.4f", key=f"composite_factor_{name}")
                        for i, name in enumerate(dimension_names)
                    }
                    factors = {name: value for name, value in factors.items() if value != 0.0}
                    if composite_name.strip() and factors:
                        selected_kpis.append({
                            "name": composite_name.strip(),
                            "source": next(iter(factors)),
                            "source_type": "dimension",
                            "aggregation": "dimension_per_output",
                            "per_output": composite_output,
                            "weights": factors,
                            "direction": "minimize",
                            "weight": composite_weight,
                            "selected": True
                        })
        else:
            st.warning("No candidate KPIs were detected. The experiment cannot be ranked until at least one KPI is defined.")

        # ========================================================
        # Decision variable selection
        # ========================================================

        selected_decision_variables = []

        if candidate_variables:
            with st.expander(f"Select Decision Variables ({len(candidate_variables)} detected)", expanded=False):
                st.markdown(
                    """
                    Select what should vary across candidate configurations.
                    The tool generates one candidate for each combination of selected values.
                    """
                )

                for idx, var in enumerate(candidate_variables):
                    with st.container(border=True):
                        col1, col2 = st.columns([2.4, 2])

                        default_selected = (
                            idx == 0 and var.get("variable_type") == "integer"
                        )

                        selected = col1.checkbox(
                            label=var["name"],
                            value=default_selected,
                            key=f"var_selected_{idx}"
                        )

                        st.caption(var.get("reason", ""))

                        if var.get("variable_type") == "integer":
                            suggested_values = var.get("suggested_values", [])

                            selected_values = col2.multiselect(
                                "Candidate values",
                                options=suggested_values,
                                default=suggested_values if selected else [],
                                key=f"var_values_{idx}"
                            )

                            if selected:
                                selected_decision_variables.append({
                                    "name": var["name"],
                                    "source": var["source"],
                                    "source_type": var["source_type"],
                                    "variable_type": "integer",
                                    "selected": True,
                                    "selected_values": selected_values
                                })

                        elif var.get("variable_type") == "stochastic_parameter":
                            st.write("Current distribution:")
                            st.json(var.get("current_distribution", {}))

                            st.caption(
                                "Select this variable if you want to compare alternative stochastic parameters for this transition."
                            )

                            alternative_text = st.text_area(
                                "Alternative distributions as JSON list, add current distribution above to list if you want to include it:",
                                value="",
                                placeholder='[{"type": "expon", "a": 1.0, "b": 0.0, "c": 0.0}, {"type": "expon", "a": 2.0, "b": 0.0, "c": 0.0}]',
                                key=f"stoch_alt_{idx}"
                            )

                            alternative_values = None

                            if selected and alternative_text.strip():
                                try:
                                    alternative_values = json.loads(alternative_text)
                                except json.JSONDecodeError:
                                    st.error("Alternative distributions must be a valid JSON list.")

                            if selected:
                                selected_decision_variables.append({
                                    "name": var["name"],
                                    "source": var["source"],
                                    "source_type": var["source_type"],
                                    "variable_type": "stochastic_parameter",
                                    "selected": True,
                                    "alternative_values": alternative_values
                                })

                        elif var.get("variable_type") == "dimension_impact":
                            st.write(
                                f"Current impact: `{var.get('dimension')}` / `{var.get('impact_type')}` = `{var.get('current_value')}`"
                            )

                            suggested_values = var.get("suggested_values", [])
                            selected_values = col2.multiselect(
                                "Candidate impact values",
                                options=suggested_values,
                                default=suggested_values if selected else [],
                                key=f"dimension_impact_values_{idx}"
                            )

                            if selected:
                                selected_decision_variables.append({
                                    "name": var["name"],
                                    "source": var["source"],
                                    "source_type": var["source_type"],
                                    "variable_type": "dimension_impact",
                                    "dimension": var.get("dimension"),
                                    "impact_type": var.get("impact_type"),
                                    "selected": True,
                                    "selected_values": selected_values
                                })
        else:
            st.warning("No candidate decision variables were detected. The experiment cannot generate alternatives automatically.")

        # ========================================================
        # Decision alternatives (options binding several parameters)
        # ========================================================

        bindable_parameters = decision_schema.get("bindable_parameters", [])
        alternative_rows = []

        if bindable_parameters:
            with st.expander("Define decision alternatives", expanded=False):
                st.markdown(
                    """
                    Define choices that change several model parameters together, such as a machine
                    technology or an operating policy. Each row binds one parameter of one option to a value
                    from a datasheet or measurement. Leave the parameter empty for an option that keeps the
                    model unchanged (e.g. the current technology). Delays accept a number (fixed delay),
                    `x1.1` (scale the current distribution) or a JSON distribution.
                    """
                )
                with st.container(border=True):
                    st.caption("Model parameters available for binding")
                    st.dataframe(
                        [{"parameter": p["id"], "current value": json.dumps(p["current"])}
                         for p in bindable_parameters],
                        use_container_width=True,
                        hide_index=True
                    )
                edited = st.data_editor(
                    [{"variable": "", "option": "", "parameter": "", "value": ""}],
                    num_rows="dynamic",
                    use_container_width=True,
                    column_config={
                        "parameter": st.column_config.SelectboxColumn(
                            "parameter", options=[""] + [p["id"] for p in bindable_parameters]
                        )
                    },
                    key="alternative_bindings"
                )
                alternative_rows = list(edited) if isinstance(edited, list) else edited.to_dict("records")

        # ========================================================
        # Simulation settings
        # ========================================================

        with st.expander("Simulation Settings", expanded=False):
            col1, col2, col3, col4 = st.columns(4)

            horizon = col1.number_input(
                "Simulation horizon",
                min_value=1.0,
                value=168.0,
                step=1.0
            )

            time_unit = col2.selectbox(
                "Time unit",
                options=["hours", "minutes", "days"],
                index=0
            )

            replications = col3.number_input(
                "Replications",
                min_value=1,
                value=50,
                step=1
            )

            confidence_level = col4.selectbox(
                "Confidence level",
                options=[0.90, 0.95, 0.99],
                index=1
            )

            warm_up = st.number_input(
                "Warm-up period",
                min_value=0.0,
                value=0.0,
                step=1.0
            )

            normalize_kpis = st.checkbox(
                "Normalize KPIs before scoring",
                value=True
            )

        # ========================================================
        # Advanced metadata
        # ========================================================

        with st.expander("Advanced Metadata", expanded=False):
            st.markdown(
                """
                These fields are saved for traceability. They do not directly change the MDPySPN simulation logic.
                """
            )

            decision_name = st.text_input(
                "Decision problem name",
                value="generated_experiment"
            )

            decision_description = st.text_area(
                "Short description",
                value="Experiment generated from uploaded MDPNML model.",
                height=80
            )

            decision_goal = st.text_input(
                "Decision goal",
                value="compare_candidate_configurations"
            )

            objective_type = st.selectbox(
                "Objective type",
                options=["weighted_kpi"],
                index=0
            )

            ranking_method = st.selectbox(
                "Ranking method",
                options=["weighted_score"],
                index=0
            )

        submitted = st.form_submit_button("Generate W and Run MDPySPN Experiment")

    # ============================================================
    # Handle form submission
    # ============================================================

    if submitted:
        total_weight = sum(kpi["weight"] for kpi in selected_kpis)

        validation_errors = []

        if not selected_kpis:
            validation_errors.append("Select at least one KPI.")

        if total_weight <= 0:
            validation_errors.append("The selected KPI weights must sum to more than 0.")

        for var in selected_decision_variables:
            if var["variable_type"] == "integer" and not var.get("selected_values"):
                validation_errors.append(
                    f"Decision variable '{var['name']}' has no selected values."
                )

            if var["variable_type"] == "stochastic_parameter" and not var.get("alternative_values"):
                validation_errors.append(
                    f"Decision variable '{var['name']}' needs alternative distributions."
                )

            if var["variable_type"] == "dimension_impact" and not var.get("selected_values"):
                validation_errors.append(
                    f"Decision variable '{var['name']}' has no selected impact values."
                )

        try:
            selected_decision_variables += build_alternative_variables(alternative_rows, bindable_parameters)
        except (ValueError, TypeError) as error:
            validation_errors.append(f"Decision alternatives: {error}")

        if validation_errors:
            for error in validation_errors:
                st.error(error)
            return

        completed_input = {
            "decision_problem": {
                "name": decision_name,
                "description": decision_description,
                "goal": decision_goal,
                "objective_type": objective_type
            },
            "kpis": selected_kpis,
            "decision_variables": selected_decision_variables,
            "constraints": [],
            "experiment_settings": {
                "horizon": horizon,
                "time_unit": time_unit,
                "warm_up": warm_up,
                "replications": int(replications),
                "confidence_level": confidence_level,
                "seed_strategy": "common_random_numbers"
            },
            "evaluation": {
                "ranking_method": ranking_method,
                "normalize_kpis": normalize_kpis
            }
        }

        try:
            completed_input_path = work_dir / "completed_decision_input.json"
            experiment_plan_path = work_dir / "experiment_tuple_set_W.json"

            save_json(completed_input, completed_input_path)

            experiment_plan = generate_experiment_tuples(completed_input)
            save_json(experiment_plan, experiment_plan_path)

            st.success("Experiment tuple set W generated.")

            c1, c2, c3 = st.columns(3)
            c1.metric("Candidates", experiment_plan["number_of_candidates"])
            c2.metric("Replications per candidate", experiment_plan["number_of_replications_per_candidate"])
            c3.metric("Total simulation runs", experiment_plan["total_simulation_runs"])

            with st.spinner("Running MDPySPN simulation experiment..."):
                replication_df, summary_df, ranked_df = execute_experiment_pipeline(
                    mdpnml_file=str(pnml_path),
                    experiment_plan_file=str(experiment_plan_path),
                    output_dir=str(work_dir)
                )

            st.success("Simulation experiment completed.")

            active["results"] = {
                "completed_input": completed_input,
                "experiment_plan": experiment_plan,
                "replication_df": replication_df,
                "summary_df": summary_df,
                "ranked_df": ranked_df,
            }

        except Exception as e:
            st.error(f"Experiment execution failed: {e}")

    # ============================================================
    # Show stored results
    # ============================================================

    results = active.get("results")

    if results:
        completed_input = results["completed_input"]
        experiment_plan = results["experiment_plan"]
        replication_df = results["replication_df"]
        summary_df = results["summary_df"]
        ranked_df = results["ranked_df"]
        as_is = results.get("as_is", False)

        if as_is:
            st.subheader("Results of the model as it is")
            st.caption("Mean of each KPI over all replications, with the half-width of the confidence interval. "
                       "Nothing is ranked, because only one configuration was run.")
            row = summary_df.iloc[0]
            kpi_rows = []
            for kpi in completed_input["kpis"]:
                name = kpi["name"]
                if f"{name}_mean" not in row:
                    continue
                kpi_rows.append({
                    "KPI": name,
                    "mean": row[f"{name}_mean"],
                    "± (CI half-width)": row.get(f"{name}_ci_half_width"),
                    "median": row.get(f"{name}_median"),
                    "std": row.get(f"{name}_std"),
                })
            st.dataframe(pd.DataFrame(kpi_rows), use_container_width=True, hide_index=True)
        else:
            st.subheader("Candidate Ranking")
            st.dataframe(ranked_df, use_container_width=True)

            st.subheader("Candidate Summary")
            st.dataframe(summary_df, use_container_width=True)

        with st.expander("Replication Results"):
            st.dataframe(replication_df, use_container_width=True)

        with st.expander("Generated completed decision-maker input"):
            st.json(completed_input)

        st.download_button(
            label="Download completed_decision_input.json",
            data=json.dumps(completed_input, indent=2),
            file_name="completed_decision_input.json",
            mime="application/json"
        )

        st.download_button(
            label="Download experiment_tuple_set_W.json",
            data=json.dumps(experiment_plan, indent=2),
            file_name="experiment_tuple_set_W.json",
            mime="application/json"
        )

        if not as_is:
            st.download_button(
                label="Download candidate_ranking.csv",
                data=ranked_df.to_csv(index=False),
                file_name="candidate_ranking.csv",
                mime="text/csv"
            )

        st.download_button(
            label="Download candidate_summary.csv",
            data=summary_df.to_csv(index=False),
            file_name="candidate_summary.csv",
            mime="text/csv"
        )

        st.download_button(
            label="Download replication_results.csv",
            data=replication_df.to_csv(index=False),
            file_name="replication_results.csv",
            mime="text/csv"
        )


# ============================================================
# Session state setup
# ============================================================

if "parsed" not in st.session_state:
    st.session_state.parsed = False

if "work_dir" not in st.session_state:
    st.session_state.work_dir = None

# Base model: populated once by "Parse MDPNML", never mutated afterward.
# Shape: {pnml_path, metadata, model_interface, decision_schema,
#         validation_report, spn_model, results}
if "base" not in st.session_state:
    st.session_state.base = None


# ============================================================
# Main interface
# ============================================================

apply_kit_style()
show_app_header()

st.markdown(
    """
    Turn a multidimensional stochastic Petri net model into decision-input requirements,
    executable MDPySPN simulation experiments, and ranked results.
    """
)

mdpnml_url = "https://www.scitepress.org/Papers/2026/143355/143355.pdf"


def _set_base_from_pipeline_result(pnml_path, spn_model, metadata, model_interface, decision_schema, validation_report):
    st.session_state.base = {
        "pnml_path": pnml_path,
        "metadata": metadata,
        "model_interface": model_interface,
        "decision_schema": decision_schema,
        "validation_report": validation_report,
        "spn_model": spn_model,
        "results": None,
    }
    st.session_state.parsed = True


st.markdown("MDPNML example/profile description can be found [here](%s)." % mdpnml_url)
show_supported_mdpnml_profile()

uploaded_file = st.file_uploader(
    "Upload MDPNML file",
    type=["mdpnml", "pnml", "xml"]
)

if uploaded_file is not None:
    work_dir = Path("streamlit_output")
    work_dir.mkdir(parents=True, exist_ok=True)

    pnml_path = work_dir / uploaded_file.name

    with open(pnml_path, "wb") as f:
        f.write(uploaded_file.getbuffer())

    st.session_state.work_dir = work_dir

    st.success(f"Uploaded file: {uploaded_file.name}")

    if st.button("Parse MDPNML and Generate Decision Input Requirements"):
        with st.spinner("Parsing MDPNML and generating decision-input requirements..."):
            spn_model, metadata, model_interface, decision_schema, validation_report = run_pipeline(
                mdpnml_path=str(pnml_path),
                output_dir=str(work_dir)
            )

        _set_base_from_pipeline_result(
            pnml_path, spn_model, metadata, model_interface, decision_schema, validation_report
        )
        st.success("Generation completed.")


# ============================================================
# Navigation after parsing
# ============================================================

if st.session_state.parsed and st.session_state.base is not None:
    work_dir = st.session_state.work_dir

    active = st.session_state.base

    metadata = active["metadata"]
    model_interface = active["model_interface"]
    decision_schema = active["decision_schema"]
    validation_report = active["validation_report"]
    pnml_path = active["pnml_path"]

    section = st.radio(
        "Navigation",
        [
            "Validation",
            "Process Flow View",
            "Model Summary",
            "Decision Input Requirements",
            "Run Experiment",
            "Raw Metadata"
        ],
        horizontal=True,
        key="active_section"
    )

    if section == "Validation":
        st.header("MDPNML / MDPySPN Profile Validation")

        if validation_report is not None:
            show_validation_report(validation_report)
        else:
            st.warning("No validation report found. Make sure the validator is connected to the pipeline.")

    elif section == "Process Flow View":
        show_petri_net_view(active["spn_model"])

    elif section == "Model Summary":
        st.header("Extracted Candidate KPIs and Decision Variables Γ")

        show_candidate_kpis(model_interface)
        show_candidate_decision_variables(model_interface)

        with st.expander("Full Model Summary JSON"):
            st.json(model_interface)

    elif section == "Decision Input Requirements":
        st.header("Generated Decision-Input Requirements I_req")

        st.json(decision_schema)

        schema_text = json.dumps(decision_schema, indent=2)

        st.download_button(
            label="Download decision_input_requirements.json",
            data=schema_text,
            file_name="decision_input_requirements.json",
            mime="application/json"
        )

    elif section == "Run Experiment":
        experiment_output_dir = Path(pnml_path).parent
        build_experiment_form(
            decision_schema=decision_schema,
            pnml_path=pnml_path,
            work_dir=experiment_output_dir,
            active=active,
        )

    elif section == "Raw Metadata":
        st.header("Raw Parsed Metadata")
        st.json(metadata)

else:
    st.info("Upload an MDPNML file and click the parse button to start.")
