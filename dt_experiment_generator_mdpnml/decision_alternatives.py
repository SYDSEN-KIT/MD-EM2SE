"""Decision options: named options that set several model parameters at once.

A decision such as the oven switch-off rule or the soldering schedule is usually not one model parameter.
A new sealer, for example, changes the cycle time, the power and the defect rate together, and varying these
one by one would also give combinations that do not exist. The decision-maker therefore defines each option
as a set of parameter values from the list of adjustable settings
(mdpnml_to_decision_schema.build_bindable_parameters), taken from datasheets or measurements.

The options are given as rows {variable, option, parameter, value}. An option with one row and an empty
parameter is the model as it is (e.g. the current practice). Values:
  - dimension impact, routing weight, initial marking: a number
  - distribution: a number (fixed delay), "x<factor>" to stretch the current distribution in time
    (e.g. "x1.11"), or a JSON object {"type": ..., "a": ..., "b": ..., "c": ...}
"""
import copy
import json

# Location and scale arguments of each distribution type in the (a, b, c) order of MDPySPN (SciPy order)
_TIME_SCALE_KEYS = {
    "det": ("a",),
    "expon": ("a", "b"),          # loc, scale
    "uniform": ("a", "b"),        # loc, scale
    "norm": ("a", "b"),           # mean, std
    "triang": ("b", "c"),         # c (shape) stays, loc, scale
    "lognorm": ("b", "c"),        # s stays, loc, scale
    "gamma": ("b", "c"),
    "weibull_min": ("b", "c"),
    "exponpow": ("b", "c"),
}


def scale_distribution(distribution, factor):
    """Stretch a delay distribution in time by `factor` (shape unchanged)."""
    keys = _TIME_SCALE_KEYS.get(distribution.get("type"))
    if keys is None:
        raise ValueError(f"Cannot scale distribution type {distribution.get('type')!r}.")
    scaled = dict(distribution)
    for key in keys:
        scaled[key] = float(scaled.get(key, 0.0)) * float(factor)
    return scaled


def _parse_distribution_value(value, current):
    if isinstance(value, dict):
        return value
    text = str(value).strip()
    if text.lower().startswith("x"):
        return scale_distribution(current, float(text[1:]))
    if text.startswith("{"):
        return json.loads(text)
    return {"type": "det", "a": float(text), "b": 0.0, "c": 0.0}


def apply_binding(changes, parameter, value):
    """Add one parameter binding to a candidate `changes` dict (in place)."""
    kind, target = parameter["kind"], parameter["target"]

    if kind == "distribution":
        changes.setdefault("transition_distributions", {})[target] = _parse_distribution_value(
            value, parameter["current"])
    elif kind == "weight":
        changes.setdefault("transition_distributions", {})[target] = {
            "type": "weight", "a": float(value), "b": 0.0, "c": 0.0}
    elif kind == "dimension_impact":
        impacts = changes.setdefault("dimension_impacts", {}).setdefault(target, [])
        impacts[:] = [impact for impact in impacts if impact.get("name") != parameter["dimension"]]
        impacts.append({"name": parameter["dimension"], "impact_type": parameter["impact_type"],
                        "impact_value": float(value)})
    elif kind == "initial_marking":
        changes.setdefault("place_tokens", {})[target] = int(value)
    else:
        raise ValueError(f"Unknown parameter kind {kind!r}.")
    return changes


def build_alternative_variables(rows, catalogue):
    """Group binding rows into `alternative` decision variables.

    Variables and options keep the order of their first appearance.
    """
    by_id = {parameter["id"]: parameter for parameter in catalogue}
    variables = {}

    for row in rows:
        variable = str(row.get("variable") or "").strip()
        option = str(row.get("option") or "").strip()
        if not variable or not option:
            continue
        options = variables.setdefault(variable, {})
        changes = options.setdefault(option, {})
        parameter_id = str(row.get("parameter") or "").strip()
        if not parameter_id:
            continue
        if parameter_id not in by_id:
            raise ValueError(f"Unknown parameter {parameter_id!r} in option {option!r} of {variable!r}.")
        apply_binding(changes, by_id[parameter_id], row.get("value"))

    return [
        {
            "name": variable,
            "source": variable,
            "source_type": "alternative",
            "variable_type": "alternative",
            "selected": True,
            "options": [{"label": label, "changes": copy.deepcopy(changes)} for label, changes in options.items()],
        }
        for variable, options in variables.items()
    ]
