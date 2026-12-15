def validate_supported_mdpnml_spn_profile(metadata, model_interface):
    """
    Validate whether the uploaded PNML file satisfies the supported MDPNML-SPN profile.

    Returns a validation report that can later be shown in the Streamlit upload interface.
    """

    report = {
        "is_supported": True,
        "status": "supported",
        "errors": [],
        "warnings": [],
        "summary": {}
    }

    places = metadata.get("places", [])
    transitions = metadata.get("transitions", [])
    arcs = metadata.get("arcs", [])

    candidate_kpis = model_interface.get("candidate_kpis", [])
    candidate_decision_variables = model_interface.get("candidate_decision_variables", [])
    stochastic_parameters = model_interface.get("stochastic_parameters", [])

    # ------------------------------------------------------------
    # Structural checks
    # ------------------------------------------------------------

    if not places:
        report["errors"].append("No places were found in the PNML file.")

    if not transitions:
        report["errors"].append("No transitions were found in the PNML file.")

    if not arcs:
        report["errors"].append("No arcs were found in the PNML file.")

    # ------------------------------------------------------------
    # Place checks
    # ------------------------------------------------------------

    for place in places:
        if not place.get("label"):
            report["warnings"].append(
                f"Place {place.get('id')} has no readable label."
            )

        if place.get("initial_tokens") is None:
            report["warnings"].append(
                f"Place {place.get('label', place.get('id'))} has no initial marking."
            )

    # ------------------------------------------------------------
    # Transition checks
    # ------------------------------------------------------------

    timed_transitions = []
    immediate_transitions = []

    for transition in transitions:
        transition_name = transition.get("name", transition.get("id"))
        transition_type = transition.get("type")

        if not transition.get("name"):
            report["warnings"].append(
                f"Transition {transition.get('id')} has no readable name."
            )

        if transition_type == "T":
            timed_transitions.append(transition)

            distribution = transition.get("distribution")

            if distribution is None:
                report["errors"].append(
                    f"Timed transition '{transition_name}' has no stochastic distribution."
                )
            else:
                dist_type = distribution.get("type")
                a = distribution.get("a")
                b = distribution.get("b")
                c = distribution.get("c")

                # Validate triangular distribution for scipy.stats.triang-style parameters
                if dist_type == "triang":
                    if a is None or not (0.0 <= float(a) <= 1.0):
                        report["errors"].append(
                            f"Timed transition '{transition_name}' has invalid triangular shape parameter a={a}. "
                            "For 'triang', parameter a must be between 0 and 1."
                        )

                    if c is None or float(c) <= 0:
                        report["errors"].append(
                            f"Timed transition '{transition_name}' has invalid triangular scale parameter c={c}. "
                            "For 'triang', parameter c must be positive."
                        )

                # Validate exponential distribution.
                # The prototype accepts both conventions:
                # - a > 0 as mean/scale in older examples
                # - b > 0 or c > 0 as scipy-style scale in exported PNML files
                if dist_type in ["expon", "exponential"]:
                    scale_candidates = []

                    for value in [a, b, c]:
                        try:
                            scale_candidates.append(float(value))
                        except (TypeError, ValueError):
                            pass

                    has_positive_scale = any(value > 0 for value in scale_candidates)

                    if not has_positive_scale:
                        report["errors"].append(
                            f"Timed transition '{transition_name}' has invalid exponential parameters "
                            f"a={a}, b={b}, c={c}. At least one scale/mean parameter must be positive."
                        )

                # Validate scipy-style lognormal distribution
                if dist_type == "lognorm":
                    if a is None or float(a) <= 0:
                        report["errors"].append(
                            f"Timed transition '{transition_name}' has invalid lognormal shape parameter a={a}. "
                            "For 'lognorm', parameter a must be positive."
                        )

                    if c is None or float(c) <= 0:
                        report["errors"].append(
                            f"Timed transition '{transition_name}' has invalid lognormal scale parameter c={c}. "
                            "For 'lognorm', parameter c must be positive."
                        )

                # Validate scipy-style gamma distribution
                if dist_type == "gamma":
                    if a is None or float(a) <= 0:
                        report["errors"].append(
                            f"Timed transition '{transition_name}' has invalid gamma shape parameter a={a}. "
                            "For 'gamma', parameter a must be positive."
                        )

                    if c is None or float(c) <= 0:
                        report["errors"].append(
                            f"Timed transition '{transition_name}' has invalid gamma scale parameter c={c}. "
                            "For 'gamma', parameter c must be positive."
                        )

                # Validate scipy-style weibull_min distribution
                if dist_type == "weibull_min":
                    if a is None or float(a) <= 0:
                        report["errors"].append(
                            f"Timed transition '{transition_name}' has invalid weibull_min shape parameter a={a}. "
                            "For 'weibull_min', parameter a must be positive."
                        )

                    if c is None or float(c) <= 0:
                        report["errors"].append(
                            f"Timed transition '{transition_name}' has invalid weibull_min scale parameter c={c}. "
                            "For 'weibull_min', parameter c must be positive."
                        )


        elif transition_type == "I":
            immediate_transitions.append(transition)

        else:
            report["warnings"].append(
                f"Transition '{transition_name}' has missing or unknown type: {transition_type}."
            )

    if not timed_transitions:
        report["warnings"].append(
            "No timed transitions were detected. The model may not represent a stochastic Petri net."
        )

    # ------------------------------------------------------------
    # Arc checks
    # ------------------------------------------------------------

    supported_arc_types = {"input", "output", "inhibitor"}

    for arc in arcs:
        arc_type = arc.get("type")

        if arc_type not in supported_arc_types:
            report["warnings"].append(
                f"Arc {arc.get('source')} -> {arc.get('target')} has unsupported or missing type: {arc_type}."
            )

    # ------------------------------------------------------------
    # Semantic checks
    # ------------------------------------------------------------

    unknown_places = [
        place for place in places
        if place.get("inferred_role") == "unknown"
    ]

    unknown_transitions = [
        transition for transition in transitions
        if transition.get("inferred_role") == "unknown"
    ]

    if len(unknown_places) == len(places) and places:
        report["warnings"].append(
            "No semantic roles were inferred for places. Meaningful KPI and state detection may require manual classification."
        )

    if len(unknown_transitions) == len(transitions) and transitions:
        report["warnings"].append(
            "No semantic roles were inferred for transitions. Event and decision-variable detection may require manual classification."
        )

    if not candidate_kpis:
        report["warnings"].append(
            "No candidate KPIs were detected. The decision-maker must define KPIs manually."
        )

    if not candidate_decision_variables:
        report["warnings"].append(
            "No candidate decision variables were detected. The decision-maker must define alternatives manually."
        )

    if not stochastic_parameters:
        report["warnings"].append(
            "No stochastic parameters were detected. Scenario variation based on stochastic transition parameters may not be available."
        )
        
    # ------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------

    report["summary"] = {
        "number_of_places": len(places),
        "number_of_transitions": len(transitions),
        "number_of_arcs": len(arcs),
        "number_of_timed_transitions": len(timed_transitions),
        "number_of_immediate_transitions": len(immediate_transitions),
        "number_of_stochastic_parameters": len(stochastic_parameters),
        "number_of_candidate_kpis": len(candidate_kpis),
        "number_of_candidate_decision_variables": len(candidate_decision_variables),
        "number_of_unknown_places": len(unknown_places),
        "number_of_unknown_transitions": len(unknown_transitions)
    }

    # ------------------------------------------------------------
    # Final status
    # ------------------------------------------------------------

    if report["errors"]:
        report["is_supported"] = False
        report["status"] = "not_supported"

    elif report["warnings"]:
        report["is_supported"] = True
        report["status"] = "supported_with_warnings"

    else:
        report["is_supported"] = True
        report["status"] = "supported"

    return report