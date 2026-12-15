import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


# ============================================================
# Optional MDPNML-SPN profile validator
# ============================================================

try:
    from mdpnml_profile_validator import validate_supported_mdpnml_spn_profile
except ImportError:
    def validate_supported_mdpnml_spn_profile(metadata, model_interface):
        return {
            "is_supported": True,
            "status": "supported_with_warnings",
            "errors": [],
            "warnings": [
                "mdpnml_profile_validator.py was not found. Validation was skipped."
            ],
            "summary": {
                "number_of_places": len(metadata.get("places", [])),
                "number_of_transitions": len(metadata.get("transitions", [])),
                "number_of_arcs": len(metadata.get("arcs", [])),
                "number_of_timed_transitions": len(
                    [t for t in metadata.get("transitions", []) if t.get("type") == "T"]
                ),
                "number_of_immediate_transitions": len(
                    [t for t in metadata.get("transitions", []) if t.get("type") == "I"]
                ),
                "number_of_stochastic_parameters": len(
                    model_interface.get("stochastic_parameters", [])
                ),
                "number_of_dimensions": len(metadata.get("dimensions", [])),
                "number_of_dimension_impact_parameters": len(
                    model_interface.get("dimension_impact_parameters", [])
                ),
                "number_of_candidate_kpis": len(
                    model_interface.get("candidate_kpis", [])
                ),
                "number_of_candidate_decision_variables": len(
                    model_interface.get("candidate_decision_variables", [])
                )
            }
        }


# ============================================================
# Automatically find MDPySPN components
# ============================================================

CURRENT_DIR = Path(__file__).resolve().parent

candidate_paths = [
    CURRENT_DIR,
    CURRENT_DIR.parent,
    CURRENT_DIR.parent / "pyspn",
    CURRENT_DIR.parent.parent,
    CURRENT_DIR.parent.parent / "pyspn"
]

components_path_found = None

for path in candidate_paths:
    if (path / "components").exists():
        components_path_found = path
        sys.path.insert(0, str(path))
        break

if components_path_found is None:
    spn = None
    print(
        "Warning: MDPySPN components not found. "
        "Metadata extraction will still work, but simulation execution will fail."
    )
else:
    from components import spn
    print("Using MDPySPN path:", components_path_found)


PNML_NS = {"pnml": "http://www.pnml.org/version-2009/grammar/pnml"}


# ============================================================
# XML helper functions
# ============================================================

def find_elements(root, tag_name):
    """
    Find PNML elements with or without XML namespaces.
    """
    elements = root.findall(f".//pnml:{tag_name}", PNML_NS)

    if not elements:
        elements = root.findall(f".//{tag_name}")

    if not elements:
        elements = root.findall(f".//{{*}}{tag_name}")

    return elements


def find_child(element, path_with_namespace, path_without_namespace=None):
    found = element.find(path_with_namespace, PNML_NS)

    if found is not None:
        return found

    if path_without_namespace is not None:
        found = element.find(path_without_namespace)

        if found is not None:
            return found

    return None


def get_text(element, path, namespace=PNML_NS, default=None):
    """
    Get text using a namespace-aware path first, then a non-namespace path.
    """
    found = element.find(path, namespace)

    if found is None:
        non_namespace_path = path.replace("pnml:", "")
        found = element.find(non_namespace_path)

    if found is None or found.text is None:
        return default

    return found.text.strip()


def normalize_transition_type(raw_type):
    """Map the transition type to MDPySPN's "T" (timed) or "I" (immediate).

    Some tools write longer types such as "timed_activity" or "immediate_case_start". These are mapped by
    their beginning; any other value is returned unchanged and reported as an unknown type later.
    """
    if raw_type in ("T", "I"):
        return raw_type
    if raw_type:
        lowered = raw_type.strip().lower()
        if lowered.startswith("timed"):
            return "T"
        if lowered.startswith("immediate"):
            return "I"
    return raw_type


def get_name_text(element, default=None):
    """
    Get a PNML name text. Falls back to the supplied default.
    """
    value = get_text(element, "pnml:name/pnml:text", default=None)

    if value is not None:
        return value

    value = get_text(element, ".//pnml:text", default=None)

    if value is not None:
        return value

    return default


def get_float_param(params, path, namespace=PNML_NS, default=0.0):
    text = get_text(params, path, namespace, default=None)

    if text is None:
        return default

    try:
        return float(text)
    except ValueError:
        return default


def get_attr_float(element, attr_names, default=0.0):
    """
    Read the first available numeric attribute from a list of possible names.
    Example: ["c", "scale"] allows both c="..." and scale="...".
    """
    for attr_name in attr_names:
        value = element.get(attr_name)

        if value is not None:
            try:
                return float(value)
            except ValueError:
                return default

    return default


def parse_arc_multiplicity(element, namespace=PNML_NS):
    """
    Parse arc multiplicity from either nested inscription text or attributes.
    Defaults to 1.
    """
    multiplicity_text = get_text(
        element,
        "pnml:inscription/pnml:text",
        namespace,
        default=None
    )

    if multiplicity_text is None:
        multiplicity_text = (
            element.get("multiplicity")
            or element.get("weight")
            or "1"
        )

    try:
        return int(float(multiplicity_text))
    except ValueError:
        return 1


def normalize_arc_type(arc_type):
    if arc_type is None:
        return None

    arc_type = str(arc_type).strip().lower()

    if arc_type in ["input", "normal", "place_to_transition", "p2t"]:
        return "input"

    if arc_type in ["output", "transition_to_place", "t2p"]:
        return "output"

    if arc_type in ["inhibitor", "inhibitorarc", "inhibitor_arc"]:
        return "inhibitor"

    return arc_type


def infer_arc_type(element, source_id, target_id, places_dict, transitions_dict):
    """
    Infer arc type if the PNML file does not explicitly provide it.

    place -> transition = input arc
    transition -> place = output arc
    explicit inhibitor arcs are still respected
    """
    explicit_type = (
        element.get("type")
        or element.get("arc_type")
        or element.get("arctype")
    )

    arc_type = normalize_arc_type(explicit_type)

    if arc_type is not None:
        return arc_type

    if source_id in places_dict and target_id in transitions_dict:
        return "input"

    if source_id in transitions_dict and target_id in places_dict:
        return "output"

    return None


# ============================================================
# Label normalization and role inference helpers
# ============================================================

def normalize_label(text):
    """
    Normalize labels so that different naming styles become easier to match.

    Examples:
    - finished_products -> finished products
    - FinishedProducts -> finished products
    - machine-1-down-state -> machine 1 down state
    """
    if text is None:
        return ""

    text = str(text)

    # Split camel case: FinishedProducts -> Finished Products
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)

    # Replace common separators with spaces
    text = re.sub(r"[_\-/]+", " ", text)

    # Remove non-alphanumeric characters except spaces
    text = re.sub(r"[^a-zA-Z0-9\s]", " ", text)

    # Normalize spaces and lowercase
    text = re.sub(r"\s+", " ", text).strip().lower()

    return text


def contains_any(label, keywords):
    return any(keyword in label for keyword in keywords)


def suggested_dimension_direction(dimension_name):
    """Minimize a dimension (energy, waste, emissions) unless its name says it should grow."""
    if contains_any(normalize_label(dimension_name), ["quality", "availability", "service level", "profit"]):
        return "maximize"
    return "minimize"


# ============================================================
# Distribution parser
# ============================================================

# Some exported MDPNML files give the distribution parameters by name in a JSON attribute
# (distribution_params_json, e.g. {"shape": ..., "loc": ..., "scale": ...} for gamma) instead of as a, b, c,
# and write "lognormal" / "exponential" instead of "lognorm" / "expon". Only the four types below are mapped.
_JSON_DISTRIBUTION_TYPE_ALIASES = {
    "lognormal": "lognorm",
    "exponential": "expon",
}

# type -> (JSON keys for a, b, c), in the order RNGFactory.get_delay passes them to scipy.stats:
# gamma, weibull_min and lognorm: a = shape, b = loc, c = scale; expon: a = loc, b = scale (= mean).
_JSON_DISTRIBUTION_PARAM_KEYS = {
    "gamma": (("shape",), ("loc",), ("scale",)),
    "weibull_min": (("shape",), ("loc",), ("scale",)),
    "lognorm": (("sigma", "s"), ("loc",), ("scale",)),
    "expon": ((), ("loc",), ("scale", "mean")),
}


def _get_json_param(params, keys):
    for key in keys:
        if key in params:
            try:
                return float(params[key])
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def _parse_json_distribution_params(element, namespace=PNML_NS):
    """Distribution given as named JSON parameters, or None if there is none."""
    raw_type = element.get("distribution") or element.get("dist") or element.get("distribution_type")
    if not raw_type:
        return None

    dist_type = _JSON_DISTRIBUTION_TYPE_ALIASES.get(raw_type.strip().lower(), raw_type.strip())
    if dist_type not in _JSON_DISTRIBUTION_PARAM_KEYS:
        return None

    params_json = element.get("distribution_params_json")
    if not params_json:
        params_elem = element.find(".//pnml:toolspecific/pnml:distribution/pnml:params_json", namespace)
        if params_elem is None:
            params_elem = element.find(".//toolspecific/distribution/params_json")
        params_json = params_elem.text if params_elem is not None else None

    if not params_json:
        return None

    try:
        params = json.loads(params_json)
    except (ValueError, TypeError):
        return None

    a_keys, b_keys, c_keys = _JSON_DISTRIBUTION_PARAM_KEYS[dist_type]
    return {
        "type": dist_type,
        "a": _get_json_param(params, a_keys),
        "b": _get_json_param(params, b_keys),
        "c": _get_json_param(params, c_keys),
    }


def parse_distribution(element, namespace=PNML_NS):
    """Read the distribution (timed) or the weight (immediate) of a transition.

    Three ways of writing a distribution are accepted:

    1. nested:
       <distribution>
         <type>lognorm</type>
         <parameters><a>...</a><b>...</b><c>...</c></parameters>
       </distribution>

    2. as attributes:
       <transition type="T" distribution="lognorm" a="..." b="..." c="...">

    3. as named JSON parameters (exported by other tools):
       <transition distribution="gamma" distribution_params_json='{"shape": ..., "loc": ..., "scale": ...}'>
       This is checked first, because such files can also contain a <distribution> element without
       <parameters>, which would otherwise be read as style 1 with all parameters 0.

    The weight of an immediate transition is read from <weight>...</weight> or weight="...".
    """

    json_params = _parse_json_distribution_params(element, namespace)
    if json_params is not None:
        return json_params

    # ------------------------------------------------------------
    # Nested distribution style
    # ------------------------------------------------------------

    dist_elem = element.find(".//pnml:distribution", namespace)

    if dist_elem is None:
        dist_elem = element.find(".//distribution")

    if dist_elem is not None:
        dist_type = get_text(dist_elem, "pnml:type", namespace, default=None)

        if dist_type is None:
            dist_type = get_text(dist_elem, "type", namespace, default=None)

        params = dist_elem.find("pnml:parameters", namespace)

        if params is None:
            params = dist_elem.find("parameters")

        if params is None:
            return {
                "type": dist_type,
                "a": 0.0,
                "b": 0.0,
                "c": 0.0
            }

        return {
            "type": dist_type,
            "a": get_float_param(params, "pnml:a", namespace),
            "b": get_float_param(params, "pnml:b", namespace),
            "c": get_float_param(params, "pnml:c", namespace)
        }

    # ------------------------------------------------------------
    # Attribute-based distribution style
    # Example:
    # <transition distribution="lognorm" a="..." b="..." c="...">
    # ------------------------------------------------------------

    attr_dist_type = (
        element.get("distribution")
        or element.get("dist")
        or element.get("distribution_type")
    )

    if attr_dist_type is not None:
        # also accept "lognormal" / "exponential" here
        dist_type = _JSON_DISTRIBUTION_TYPE_ALIASES.get(attr_dist_type.strip().lower(), attr_dist_type.strip())

        return {
            "type": dist_type,
            "a": get_attr_float(element, ["a", "shape"], default=0.0),
            "b": get_attr_float(element, ["b", "loc"], default=0.0),
            "c": get_attr_float(element, ["c", "scale"], default=0.0)
        }

    # ------------------------------------------------------------
    # Nested weight style
    # ------------------------------------------------------------

    weight_elem = element.find(".//pnml:weight", namespace)

    if weight_elem is None:
        weight_elem = element.find(".//weight")

    if weight_elem is not None and weight_elem.text is not None:
        try:
            return {
                "type": "weight",
                "a": float(weight_elem.text),
                "b": 0.0,
                "c": 0.0
            }
        except ValueError:
            return None

    # ------------------------------------------------------------
    # Attribute-based weight style
    # Example:
    # <transition type="I" weight="0.5">
    # ------------------------------------------------------------

    attr_weight = element.get("weight")

    if attr_weight is not None:
        try:
            return {
                "type": "weight",
                "a": float(attr_weight),
                "b": 0.0,
                "c": 0.0
            }
        except ValueError:
            return None

    return None




# ============================================================
# MDPNML dimension parser helpers
# ============================================================

def parse_dimensions(root):
    """
    Parse optional MDPNML declared dimensions:

    <dimensions>
      <dimension name="time"/>
      <dimension name="Energy"/>
      <dimension name="Co2"/>
    </dimensions>
    """
    dimensions = []
    seen = set()

    for element in find_elements(root, "dimension"):
        name = element.get("name") or get_text(element, "pnml:name/pnml:text", default=None)

        if name is None:
            continue

        name = name.strip()
        if not name or name in seen:
            continue

        dimensions.append({"name": name})
        seen.add(name)

    return dimensions


def parse_impacted_dimensions(transition_element, namespace=PNML_NS):
    """
    Parse MDPNML transition impact annotations:

    <impactedDimensions>
      <impactedDimension name="Energy">
        <impactType>rate</impactType>
        <impactValue>10</impactValue>
      </impactedDimension>
    </impactedDimensions>

    Supported impact types are kept as strings because the simulator owns
    the detailed semantics: rate, delta, dist, or any future extension.
    """
    impacted_elements = transition_element.findall(
        ".//pnml:impactedDimension",
        namespace
    )

    if not impacted_elements:
        impacted_elements = transition_element.findall(".//impactedDimension")

    if not impacted_elements:
        impacted_elements = transition_element.findall(".//{*}impactedDimension")

    impacts = []

    for impacted in impacted_elements:
        dimension_name = impacted.get("name")
        impact_type = get_text(impacted, "pnml:impactType", namespace, default=None)

        if impact_type is None:
            impact_type = get_text(impacted, "impactType", namespace, default=None)

        impact_value_raw = get_text(impacted, "pnml:impactValue", namespace, default=None)

        if impact_value_raw is None:
            impact_value_raw = get_text(impacted, "impactValue", namespace, default=None)

        try:
            impact_value = float(impact_value_raw)
        except (TypeError, ValueError):
            impact_value = impact_value_raw

        impacts.append({
            "name": dimension_name,
            "impact_type": impact_type,
            "impact_value": impact_value
        })

    return impacts


def apply_dimension_impacts_to_transition(transition_obj, impacted_dimensions, metadata, transition_name):
    """Attach the dimension impacts of a transition to the MDPySPN transition object.

    If the MDPySPN version has no matching method, the impacts are only kept in the metadata.
    """
    if transition_obj is None:
        return

    for impact in impacted_dimensions:
        dimension_name = impact.get("name")
        impact_type = impact.get("impact_type")
        impact_value = impact.get("impact_value")

        if not dimension_name or not impact_type:
            metadata["warnings"].append(
                f"Transition '{transition_name}' has an incomplete dimension impact: {impact}."
            )
            continue

        method = getattr(transition_obj, "add_dimension_change", None)

        if method is None:
            metadata["warnings"].append(
                f"Transition '{transition_name}' has a dimension impact for '{dimension_name}', "
                "but this MDPySPN version does not expose Transition.add_dimension_change(...)."
            )
            continue

        try:
            method(dimension_name, impact_type, impact_value)
        except Exception as exc:
            metadata["warnings"].append(
                f"Transition '{transition_name}' dimension impact for '{dimension_name}' could not be attached: {exc}."
            )


# ============================================================
# Guard functions
# ============================================================

# Guards are a fixed set of comparisons, not free-text expressions, so nothing from a file is evaluated as code.
GUARD_OPERATORS = {
    "less_than": lambda a, b: a < b,
    "less_than_or_equal": lambda a, b: a <= b,
    "greater_than": lambda a, b: a > b,
    "greater_than_or_equal": lambda a, b: a >= b,
    "equal": lambda a, b: a == b,
    "not_equal": lambda a, b: a != b,
}


def parse_guard_function(transition_element, namespace=PNML_NS):
    """
    Parse an optional MDPNML guard function annotation:

    <guardFunction>
      <dimension>Battery.AGV1</dimension>
      <operator>less_than</operator>
      <threshold>20.0</threshold>
    </guardFunction>

    Returns {"dimension", "operator", "threshold"} or None if absent/incomplete.
    """
    guard_element = transition_element.find(".//pnml:guardFunction", namespace)

    if guard_element is None:
        guard_element = transition_element.find(".//guardFunction")

    if guard_element is None:
        return None

    dimension_name = get_text(guard_element, "pnml:dimension", namespace, default=None)

    if dimension_name is None:
        dimension_name = get_text(guard_element, "dimension", namespace, default=None)

    operator = get_text(guard_element, "pnml:operator", namespace, default=None)

    if operator is None:
        operator = get_text(guard_element, "operator", namespace, default=None)

    threshold_raw = get_text(guard_element, "pnml:threshold", namespace, default=None)

    if threshold_raw is None:
        threshold_raw = get_text(guard_element, "threshold", namespace, default=None)

    if not dimension_name or not operator or threshold_raw is None:
        return None

    try:
        threshold = float(threshold_raw)
    except (TypeError, ValueError):
        return None

    return {"dimension": dimension_name, "operator": operator, "threshold": threshold}


def apply_guard_function_to_transition(transition_obj, guard_spec, spn_model, metadata, transition_name):
    """Attach a guard function (see parse_guard_function) to the MDPySPN transition object, if the MDPySPN version
    has Transition.set_guard_function.
    """
    if transition_obj is None or guard_spec is None:
        return

    dimension_name = guard_spec.get("dimension")
    operator = guard_spec.get("operator")
    threshold = guard_spec.get("threshold")

    op_fn = GUARD_OPERATORS.get(operator)

    if op_fn is None:
        metadata["warnings"].append(
            f"Transition '{transition_name}' has a guard function with unsupported operator '{operator}'."
        )
        return

    method = getattr(transition_obj, "set_guard_function", None)

    if method is None:
        metadata["warnings"].append(
            f"Transition '{transition_name}' has a guard function, but this MDPySPN "
            "version does not expose Transition.set_guard_function(...)."
        )
        return

    def guard():
        return op_fn(spn_model.get_dimension_value(dimension_name), threshold)

    try:
        method(guard)
    except Exception as exc:
        metadata["warnings"].append(
            f"Transition '{transition_name}' guard function could not be attached: {exc}."
        )


# ============================================================
# Role inference
# ============================================================

def infer_place_role(label, is_resource_hint=False):
    """Role of a place from its label.

    If the file marks the place as a resource (isResource="true"), it is a resource whatever its label says.
    """
    if is_resource_hint:
        return "candidate_resource"

    label_norm = normalize_label(label)

    output_keywords = [
        "finished",
        "completed",
        "complete product",
        "complete products",
        "completed product",
        "completed products",
        "final product",
        "final products",
        "final output",
        "output",
        "delivered",
        "delivery",
        "livra",
        "good product",
        "good products",
        "good unit",
        "good units",
        "accepted product",
        "accepted products",
        "accepted unit",
        "accepted units",
        "ok product",
        "ok products",
        "ok unit",
        "ok units"
    ]

    quality_loss_keywords = [
        "scrap",
        "waste",
        "reject",
        "rejected",
        "defect",
        "defects",
        "defective",
        "nonconforming",
        "non conforming",
        "failed product",
        "failed products",
        "failed unit",
        "failed units",
        "bad product",
        "bad products",
        "bad unit",
        "bad units",
        "nok"
    ]

    downtime_keywords = [
        "down",
        "failed state",
        "failure state",
        "broken",
        "unavailable",
        "out of service",
        "stopped due to failure",
        "machine failure"
    ]

    resource_keywords = [
        "technician",
        "operator",
        "worker",
        "labor",
        "staff",
        "mechanic",
        "repair crew",
        "maintenance crew",
        "resource",
        "server",
        "station",
        "machine",
        "tool",
        "robot",
        "line"
    ]

    resource_available_keywords = [
        "standby",
        "idle",
        "available",
        "free",
        "ready"
    ]

    buffer_keywords = [
        "queue",
        "buffer",
        "wip",
        "backlog",
        "waiting",
        "storage",
        "inventory",
        "arrival",
        "arrivals",
        "incoming",
        "input",
        "raw",
        "batch",
        "part a",
        "part b",
        "intermediate"
    ]

    process_keywords = [
        "processing",
        "process",
        "machining",
        "filling",
        "sealing",
        "assembly",
        "assembling",
        "inspection",
        "testing",
        "packaging",
        "painting",
        "cutting",
        "drilling",
        "welding",
        "repairing",
        "maintenance in progress",
        "busy"
    ]

    # Priority order matters.
    if contains_any(label_norm, quality_loss_keywords):
        return "candidate_quality_kpi"

    if contains_any(label_norm, downtime_keywords):
        return "candidate_downtime_state"

    if contains_any(label_norm, output_keywords):
        return "candidate_output_kpi"

    if (
        contains_any(label_norm, resource_keywords)
        and contains_any(label_norm, resource_available_keywords)
    ):
        return "candidate_resource"

    if contains_any(label_norm, [
        "technician available",
        "operator available",
        "worker available",
        "mechanic available"
    ]):
        return "candidate_resource"

    if contains_any(label_norm, buffer_keywords):
        return "candidate_buffer_kpi"

    if contains_any(label_norm, process_keywords):
        return "candidate_process_state"

    return "unknown"


def infer_transition_role(name):
    name_norm = normalize_label(name)

    arrival_keywords = [
        "arrival",
        "arrive",
        "new batch",
        "new order",
        "order arrival",
        "incoming",
        "input arrival",
        "demand",
        "release order"
    ]

    start_keywords = [
        "start",
        "begin",
        "launch",
        "enter",
        "move to",
        "send to"
    ]

    completion_keywords = [
        "complete",
        "completes",
        "completed",
        "finish",
        "finishes",
        "finished",
        "end",
        "done",
        "delivered",
        "livra"
    ]

    failure_keywords = [
        "fail",
        "failure",
        "breakdown",
        "break down",
        "fault",
        "stop due to failure",
        "machine stops"
    ]

    repair_keywords = [
        "repair",
        "fix",
        "restore",
        "recovery",
        "recovered"
    ]

    maintenance_keywords = [
        "maintenance",
        "preventive maintenance",
        "pm",
        "service",
        "servicing"
    ]

    quality_pass_keywords = [
        "quality passed",
        "inspection passed",
        "pass",
        "accepted",
        "ok",
        "good"
    ]

    quality_fail_keywords = [
        "quality failed",
        "inspection failed",
        "fail quality",
        "reject",
        "rejected",
        "scrap",
        "defect",
        "defective",
        "nok"
    ]

    production_keywords = [
        "machining",
        "processing",
        "filling",
        "sealing",
        "assembly",
        "inspection",
        "packaging",
        "cutting",
        "welding",
        "painting",
        "drilling"
    ]

    # Priority order matters.
    if contains_any(name_norm, failure_keywords):
        return "candidate_failure_transition"

    if contains_any(name_norm, repair_keywords):
        return "candidate_repair_transition"

    if contains_any(name_norm, maintenance_keywords):
        return "candidate_maintenance_transition"

    if contains_any(name_norm, arrival_keywords):
        return "candidate_arrival_transition"

    if contains_any(name_norm, quality_fail_keywords):
        return "candidate_quality_fail_transition"

    if contains_any(name_norm, quality_pass_keywords):
        return "candidate_quality_pass_transition"

    if contains_any(name_norm, completion_keywords):
        return "candidate_completion_transition"

    if contains_any(name_norm, start_keywords):
        return "candidate_start_transition"

    if contains_any(name_norm, production_keywords):
        return "candidate_process_transition"

    return "unknown"


# ============================================================
# MDPNML parser: A -> M + metadata
# ============================================================

def parse_mdpnml_to_mdspn_and_metadata(
    mdpnml_path,
    place_token_overrides=None,
    transition_distribution_overrides=None,
    dimension_impact_overrides=None
):
    print(f"\nParsing MDPNML file: {mdpnml_path}")

    if place_token_overrides is None:
        place_token_overrides = {}

    if transition_distribution_overrides is None:
        transition_distribution_overrides = {}

    if dimension_impact_overrides is None:
        dimension_impact_overrides = {}

    tree = ET.parse(mdpnml_path)
    root = tree.getroot()

    metadata = {
        "model_type": "MDPNML",
        "dimensions": parse_dimensions(root),
        "places": [],
        "transitions": [],
        "arcs": [],
        "warnings": []
    }

    places_dict = {}
    transitions_dict = {}

    spn_model = None

    if spn is not None:
        dimension_names = [
            dimension.get("name")
            for dimension in metadata.get("dimensions", [])
            if dimension.get("name")
        ]
        spn_model = spn.SPN(dimensions=dimension_names)

    # ------------------------------------------------------------
    # Places
    # ------------------------------------------------------------

    print("Parsing places.")

    for element in find_elements(root, "place"):
        place_id = element.get("id")

        label = get_name_text(element, default=place_id)

        initial_marking_text = get_text(
            element,
            "pnml:initialMarking/pnml:text",
            default=None
        )

        if initial_marking_text is None:
            initial_marking_text = element.get("initialMarking") or element.get("initial_marking") or "0"

        try:
            initial_tokens = int(float(initial_marking_text))
        except ValueError:
            initial_tokens = 0
            metadata["warnings"].append(
                f"Place '{label}' has invalid initial marking. Defaulted to 0."
            )

        if label in place_token_overrides:
            initial_tokens = int(place_token_overrides[label])

        dimension_tracked = element.get("dimensionTracked") or element.get("dimension_tracked")
        is_resource = (element.get("isResource") or element.get("is_resource") or "").strip().lower() == "true"

        place_obj = None

        if spn is not None:
            place_kwargs = {}
            if dimension_tracked:
                # In MDPySPN, DoT=1 marks a place whose residence duration can drive
                # rate-based dimension impacts, e.g. idle energy consumption.
                place_kwargs["DoT"] = 1
                place_kwargs["dimension_tracked"] = dimension_tracked

            place_obj = spn.Place(label, initial_tokens, **place_kwargs)
            spn_model.add_place(place_obj)

        places_dict[place_id] = place_obj

        metadata["places"].append({
            "id": place_id,
            "label": label,
            "initial_tokens": initial_tokens,
            "dimension_tracked": dimension_tracked,
            "is_resource": is_resource,
            "inferred_role": infer_place_role(label, is_resource_hint=is_resource)
        })

    # ------------------------------------------------------------
    # Transitions
    # ------------------------------------------------------------

    print("Parsing transitions.")

    for element in find_elements(root, "transition"):
        transition_id = element.get("id")
        transition_type = normalize_transition_type(element.get("type") or element.get("t_type"))

        name = get_name_text(element, default=transition_id)

        distribution = parse_distribution(element)

        if name in transition_distribution_overrides:
            distribution = transition_distribution_overrides[name]

        impacted_dimensions = parse_impacted_dimensions(element)

        if name in dimension_impact_overrides:
            override_value = dimension_impact_overrides[name]

            if isinstance(override_value, dict):
                # older format: {"Energy": {"name": "Energy", "impact_type": "rate", "impact_value": 0.01}}
                override_list = list(override_value.values())
            else:
                override_list = list(override_value)

            impacts_by_dimension = {
                impact.get("name"): impact
                for impact in impacted_dimensions
                if impact.get("name")
            }

            for override_impact in override_list:
                dimension_name = override_impact.get("name")
                if dimension_name:
                    impacts_by_dimension[dimension_name] = override_impact

            impacted_dimensions = list(impacts_by_dimension.values())

        guard_function = parse_guard_function(element)

        if transition_type == "T" and distribution is None:
            metadata["warnings"].append(
                f"Timed transition '{name}' has no distribution."
            )

        if transition_type == "I":
            if distribution is None:
                metadata["warnings"].append(
                    f"Immediate transition '{name}' has no weight."
                )
            elif distribution.get("type") != "weight":
                metadata["warnings"].append(
                    f"Immediate transition '{name}' has a non-weight distribution."
                )

        if transition_type not in ["T", "I"]:
            metadata["warnings"].append(
                f"Transition '{name}' has missing or unknown type: {transition_type}."
            )

        transition_obj = None

        # a transition with an unknown type is reported above and left out of the simulation model
        if spn is not None and transition_type in ("T", "I"):
            transition_obj = spn.Transition(name, transition_type)

            if transition_type == "T" and distribution is not None:
                transition_obj.set_distribution(
                    distribution["type"],
                    distribution["a"],
                    distribution["b"],
                    distribution["c"]
                )

            elif transition_type == "I":
                if distribution is not None and distribution.get("type") == "weight":
                    transition_obj.set_weight(distribution["a"])

            apply_dimension_impacts_to_transition(
                transition_obj=transition_obj,
                impacted_dimensions=impacted_dimensions,
                metadata=metadata,
                transition_name=name
            )

            apply_guard_function_to_transition(
                transition_obj=transition_obj,
                guard_spec=guard_function,
                spn_model=spn_model,
                metadata=metadata,
                transition_name=name
            )

            spn_model.add_transition(transition_obj)

        transitions_dict[transition_id] = transition_obj

        metadata["transitions"].append({
            "id": transition_id,
            "name": name,
            "type": transition_type,
            "distribution": distribution,
            "impacted_dimensions": impacted_dimensions,
            "guard_function": guard_function,
            "inferred_role": infer_transition_role(name)
        })

    # ------------------------------------------------------------
    # Arcs
    # ------------------------------------------------------------

    print("Parsing arcs.")

    for element in find_elements(root, "arc"):
        source_id = element.get("source")
        target_id = element.get("target")

        arc_type = infer_arc_type(
            element=element,
            source_id=source_id,
            target_id=target_id,
            places_dict=places_dict,
            transitions_dict=transitions_dict
        )

        multiplicity = parse_arc_multiplicity(element)

        if arc_type is None:
            metadata["warnings"].append(
                f"Arc {source_id} -> {target_id} has missing or unknown type and could not be inferred."
            )

        if spn is not None:
            source = places_dict.get(source_id) or transitions_dict.get(source_id)
            target = places_dict.get(target_id) or transitions_dict.get(target_id)

            if source is None or target is None:
                metadata["warnings"].append(
                    f"Arc {source_id} -> {target_id} references a missing source or target."
                )
            else:
                if arc_type == "input":
                    spn_model.add_input_arc(source, target, multiplicity)

                elif arc_type == "output":
                    spn_model.add_output_arc(source, target, multiplicity)

                elif arc_type == "inhibitor":
                    # PySPN expects transition first and place second here.
                    spn_model.add_inhibitor_arc(target, source, multiplicity)

                else:
                    metadata["warnings"].append(
                        f"Arc {source_id} -> {target_id} has unsupported type: {arc_type}."
                    )

        metadata["arcs"].append({
            "source": source_id,
            "target": target_id,
            "type": arc_type,
            "multiplicity": multiplicity
        })

    print("MDPNML parsing completed.")

    return spn_model, metadata


# old name of the function
def parse_pnml_to_spn_and_metadata(
    pnml_path,
    place_token_overrides=None,
    transition_distribution_overrides=None
):
    return parse_mdpnml_to_mdspn_and_metadata(
        mdpnml_path=pnml_path,
        place_token_overrides=place_token_overrides,
        transition_distribution_overrides=transition_distribution_overrides
    )


# ============================================================
# Structural analysis: entity flow, lead time, intensity KPIs
# ============================================================

def _structure(metadata):
    """Pre/post incidence from the parsed arcs (inhibitor arcs ignored)."""
    place_label = {p["id"]: p["label"] for p in metadata["places"]}
    transition_name = {t["id"]: t["name"] for t in metadata["transitions"]}
    pre, post = {}, {}
    for arc in metadata["arcs"]:
        source, target, multiplicity = arc["source"], arc["target"], arc.get("multiplicity") or 1
        if arc.get("type") == "input" and source in place_label and target in transition_name:
            pre[(source, target)] = pre.get((source, target), 0) + multiplicity
        elif arc.get("type") == "output" and source in transition_name and target in place_label:
            post[(target, source)] = post.get((target, source), 0) + multiplicity
    sinks = [p for p in place_label
             if not any(key[0] == p for key in pre) and any(key[0] == p for key in post)]
    # A source creates tokens without consuming any. Places that a transition only reads (consumes and returns
    # the same number of tokens, e.g. a shift calendar gating order release) do not count as consumption.
    sources = [t for t in transition_name
               if all(post.get((p, tt), 0) >= m for (p, tt), m in pre.items() if tt == t)
               and any(key[1] == t for key in post)]
    return place_label, transition_name, pre, post, sinks, sources


def compute_entity_weights(metadata):
    """Find place weights w >= 0 such that sum_p w_p * M(p) counts the entities
    (e.g. orders, lots) currently in the system, for every reachable marking.

    Each transition must change the weighted count by +1 per entity created by a
    source transition, -1 per entity deposited in a sink place, and 0 otherwise
    (C^T w = b). Among all solutions, the one with minimal total weight assigns
    0 to pure resource states (machine idle, standby, warming up) and 1 to
    entity states, including joint states such as "lot in sealing" that hold a
    lot and the busy machine as one token. Purely structural: no labels needed.
    Returns ({place_label: weight}, [sink labels]) or (None, sinks) if the net
    admits no such weighting.
    """
    place_label, transition_name, pre, post, sinks, sources = _structure(metadata)
    variables = [p for p in place_label if p not in sinks]
    if not variables or not sources or not sinks:
        return None, [place_label[s] for s in sinks]

    rows, rhs = [], []
    for t in transition_name:
        rows.append([post.get((p, t), 0) - pre.get((p, t), 0) for p in variables])
        created = sum(post.get((p, t), 0) - pre.get((p, t), 0) for p in variables) if t in sources else 0
        removed = sum(post.get((s, t), 0) for s in sinks)
        rhs.append(created - removed)

    try:
        from scipy.optimize import linprog
        result = linprog(c=[1.0] * len(variables), A_eq=rows, b_eq=rhs,
                         bounds=[(0, None)] * len(variables), method="highs")
    except Exception:
        return None, [place_label[s] for s in sinks]
    if not result.success:
        return None, [place_label[s] for s in sinks]

    weights = {place_label[p]: round(float(w), 9) for p, w in zip(variables, result.x) if w > 1e-9}
    return weights, [place_label[s] for s in sinks]


def derive_structural_kpis(metadata):
    """KPIs that follow from the net structure rather than from labels:
    mean lead time (Little's law over the entity weighting) and, for every
    declared non-temporal dimension, the intensity per unit of output."""
    kpis = []
    weights, sinks = compute_entity_weights(metadata)

    if weights:
        kpis.append({
            "name": "mean_lead_time",
            "source_type": "structure",
            "source": "entity flow",
            "suggested_aggregation": "flow_time",
            "suggested_direction": "minimize",
            "wip_weights": weights,
            "exit_places": sinks,
            "reason": "Mean time an entity spends between its source transition and a sink place "
                      "(Little's law over the structurally derived entity count)."
        })

    roles = {p["label"]: p["inferred_role"] for p in metadata["places"]}
    outputs = [s for s in sinks if roles.get(s) == "candidate_output_kpi"] or \
              [s for s in sinks if roles.get(s) != "candidate_quality_kpi"]
    for dimension in metadata.get("dimensions", []):
        name = dimension.get("name")
        if not name or normalize_label(name) == "time":
            continue
        for output in outputs:
            kpis.append({
                "name": f"{name}_per_{output}",
                "source_type": "dimension",
                "source": name,
                "suggested_aggregation": "dimension_per_output",
                "suggested_direction": suggested_dimension_direction(name),
                "per_output": output,
                "reason": f"'{name}' intensity per unit in output place '{output}': separates efficiency "
                          f"from volume when candidates produce different amounts."
            })
    return kpis


def build_bindable_parameters(metadata):
    """Catalogue of model parameters a decision alternative can bind.

    Decision alternatives (a technology, an operating policy, a staffing level)
    are defined by the decision-maker as named options, each binding a coherent
    set of these parameters to values taken from datasheets or measurements.
    """
    place_label, transition_name, pre, post, sinks, sources = _structure(metadata)
    catalogue = []

    for transition in metadata["transitions"]:
        name = transition["name"]
        distribution = transition.get("distribution") or {}
        if transition.get("type") == "T" and distribution:
            catalogue.append({"id": f"delay: {name}", "kind": "distribution", "target": name,
                              "current": distribution})
        for impact in transition.get("impacted_dimensions", []):
            catalogue.append({
                "id": f"impact: {name} -> {impact.get('name')} ({impact.get('impact_type')})",
                "kind": "dimension_impact", "target": name, "dimension": impact.get("name"),
                "impact_type": impact.get("impact_type"), "current": impact.get("impact_value")})

    # Routing probabilities: weights of immediate transitions that compete for
    # the same input place (e.g. pass / rework / scrap after inspection).
    immediate = {t["id"]: t for t in metadata["transitions"] if t.get("type") == "I"}
    for place in place_label:
        competitors = [t for (p, t) in pre if p == place and t in immediate]
        if len(competitors) < 2:
            continue
        for t in competitors:
            weight = (immediate[t].get("distribution") or {}).get("a", 1.0)
            entry_id = f"routing weight: {immediate[t]['name']}"
            if not any(item["id"] == entry_id for item in catalogue):
                catalogue.append({"id": entry_id, "kind": "weight", "target": immediate[t]["name"],
                                  "current": weight})

    for place in metadata["places"]:
        if place["initial_tokens"] > 0:
            catalogue.append({"id": f"tokens: {place['label']}", "kind": "initial_marking",
                              "target": place["label"], "current": place["initial_tokens"]})
    return catalogue


# ============================================================
# Model interface extractor: metadata -> Γ
# ============================================================

def extract_model_interface(metadata):
    model_interface = {
        "model_type": metadata.get("model_type", "MDPNML"),
        "dimensions": metadata.get("dimensions", []),
        "dimension_tracked_places": [],
        "dimension_impact_parameters": [],
        "candidate_kpis": [],
        "candidate_decision_variables": [],
        "candidate_resources": [],
        "candidate_states": [],
        "candidate_events": [],
        "stochastic_parameters": [],
        "warnings": list(metadata.get("warnings", []))
    }

    # Declared MDPNML dimensions become dimension-level KPI candidates.
    # The time dimension is already handled by the ordinary SPN timing logic.
    for dimension in metadata.get("dimensions", []):
        dimension_name = dimension.get("name")
        if not dimension_name:
            continue

        if normalize_label(dimension_name) == "time":
            continue

        direction = suggested_dimension_direction(dimension_name)

        model_interface["candidate_kpis"].append({
            "name": f"total_{dimension_name}",
            "source_type": "dimension",
            "source": dimension_name,
            "suggested_aggregation": "dimension_total",
            "suggested_direction": direction,
            "reason": f"MDPNML declares '{dimension_name}' as a simulation dimension."
        })

    # ------------------------------------------------------------
    # Places -> states, KPIs, resources, decision variables
    # ------------------------------------------------------------

    for place in metadata["places"]:
        role = place["inferred_role"]

        if role == "candidate_output_kpi":
            model_interface["candidate_kpis"].append({
                "name": f"final_tokens_in_{place['label']}",
                "source_type": "place",
                "source": place["label"],
                "suggested_aggregation": "final_marking",
                "suggested_direction": "maximize",
                "reason": "Place name suggests completed or finished output."
            })

        elif role == "candidate_quality_kpi":
            model_interface["candidate_kpis"].append({
                "name": f"final_tokens_in_{place['label']}",
                "source_type": "place",
                "source": place["label"],
                "suggested_aggregation": "final_marking",
                "suggested_direction": "minimize",
                "reason": "Place name suggests scrap, waste, rejected, or defective output."
            })

        elif role == "candidate_buffer_kpi":
            model_interface["candidate_kpis"].append({
                "name": f"average_tokens_in_{place['label']}",
                "source_type": "place",
                "source": place["label"],
                "suggested_aggregation": "time_average_marking",
                "suggested_direction": "minimize",
                "reason": "Place name suggests a queue, buffer, WIP, backlog, or inventory state."
            })

        elif role == "candidate_process_state":
            model_interface["candidate_kpis"].append({
                "name": f"time_in_{place['label']}",
                "source_type": "place",
                "source": place["label"],
                "suggested_aggregation": "time_in_state",
                "suggested_direction": "context-dependent",
                "reason": "Place name suggests a processing, busy, inspection, repair, or production state."
            })

        elif role == "candidate_downtime_state":
            model_interface["candidate_kpis"].append({
                "name": f"time_in_{place['label']}",
                "source_type": "place",
                "source": place["label"],
                "suggested_aggregation": "time_in_state",
                "suggested_direction": "minimize",
                "reason": "Place name suggests downtime, failure, or unavailable state."
            })

        elif role == "candidate_resource":
            model_interface["candidate_resources"].append({
                "name": place["label"],
                "source_type": "place",
                "initial_capacity": place["initial_tokens"]
            })

            model_interface["candidate_kpis"].append({
                "name": f"time_in_{place['label']}",
                "source_type": "place",
                "source": place["label"],
                "suggested_aggregation": "time_in_state",
                "suggested_direction": "context-dependent",
                "reason": "Place name suggests an idle or available resource state."
            })

            model_interface["candidate_decision_variables"].append({
                "name": f"{place['label']}_capacity",
                "source_type": "place",
                "source": place["label"],
                "variable_type": "integer",
                "current_value": place["initial_tokens"],
                "suggested_values": [
                    place["initial_tokens"],
                    place["initial_tokens"] + 1
                ],
                "reason": "Place name suggests a configurable resource capacity."
            })

        if place.get("dimension_tracked"):
            model_interface["dimension_tracked_places"].append({
                "name": place["label"],
                "source_type": "place",
                "dimension_tracked": place.get("dimension_tracked"),
                "initial_tokens": place["initial_tokens"]
            })

        model_interface["candidate_states"].append({
            "name": place["label"],
            "source_type": "place",
            "initial_tokens": place["initial_tokens"],
            "dimension_tracked": place.get("dimension_tracked"),
            "inferred_role": role
        })

    # ------------------------------------------------------------
    # Transitions -> events, KPIs, stochastic parameters
    # ------------------------------------------------------------

    for transition in metadata["transitions"]:
        role = transition["inferred_role"]

        model_interface["candidate_events"].append({
            "name": transition["name"],
            "source_type": "transition",
            "transition_type": transition["type"],
            "impacted_dimensions": transition.get("impacted_dimensions", []),
            "inferred_role": role
        })

        for impact in transition.get("impacted_dimensions", []):
            dimension_name = impact.get("name")
            impact_type = impact.get("impact_type")
            impact_value = impact.get("impact_value")

            model_interface["dimension_impact_parameters"].append({
                "name": f"{transition['name']}_{dimension_name}_{impact_type}",
                "source_type": "transition",
                "source": transition["name"],
                "dimension": dimension_name,
                "impact_type": impact_type,
                "impact_value": impact_value
            })

            # Dimension impacts are physical properties of an operation (the
            # power draw of a sealer, the film used per seal), not choices a
            # decision-maker controls directly. They are therefore not proposed
            # as decision variables with arbitrary perturbations; they enter the
            # bindable-parameter catalogue, from which the decision-maker builds
            # feasible decision alternatives (see build_bindable_parameters).

        if role == "candidate_completion_transition":
            model_interface["candidate_kpis"].append({
                "name": f"count_{transition['name']}",
                "source_type": "transition",
                "source": transition["name"],
                "suggested_aggregation": "event_count",
                "suggested_direction": "maximize",
                "reason": "Transition name suggests completed output or throughput."
            })

        elif role == "candidate_quality_pass_transition":
            model_interface["candidate_kpis"].append({
                "name": f"count_{transition['name']}",
                "source_type": "transition",
                "source": transition["name"],
                "suggested_aggregation": "event_count",
                "suggested_direction": "maximize",
                "reason": "Transition name suggests accepted or passed quality output."
            })

        elif role == "candidate_quality_fail_transition":
            model_interface["candidate_kpis"].append({
                "name": f"count_{transition['name']}",
                "source_type": "transition",
                "source": transition["name"],
                "suggested_aggregation": "event_count",
                "suggested_direction": "minimize",
                "reason": "Transition name suggests failed quality, rejection, defect, or scrap."
            })

        elif role == "candidate_arrival_transition":
            model_interface["candidate_kpis"].append({
                "name": f"count_{transition['name']}",
                "source_type": "transition",
                "source": transition["name"],
                "suggested_aggregation": "event_count",
                "suggested_direction": "context-dependent",
                "reason": "Transition name suggests arrivals or demand entering the system."
            })

        elif role == "candidate_failure_transition":
            model_interface["candidate_kpis"].append({
                "name": f"count_{transition['name']}",
                "source_type": "transition",
                "source": transition["name"],
                "suggested_aggregation": "event_count",
                "suggested_direction": "minimize",
                "reason": "Transition name suggests machine failure or breakdown."
            })

        elif role == "candidate_repair_transition":
            model_interface["candidate_kpis"].append({
                "name": f"count_{transition['name']}",
                "source_type": "transition",
                "source": transition["name"],
                "suggested_aggregation": "event_count",
                "suggested_direction": "context-dependent",
                "reason": "Transition name suggests a repair action or repair completion."
            })

        elif role == "candidate_maintenance_transition":
            model_interface["candidate_kpis"].append({
                "name": f"count_{transition['name']}",
                "source_type": "transition",
                "source": transition["name"],
                "suggested_aggregation": "event_count",
                "suggested_direction": "context-dependent",
                "reason": "Transition name suggests maintenance or preventive maintenance."
            })

        # Timed transitions with distributions are exposed as stochastic parameters.
        distribution = transition.get("distribution")

        if (
            distribution is not None
            and transition.get("type") == "T"
            and distribution.get("type") != "weight"
        ):
            model_interface["stochastic_parameters"].append({
                "name": transition["name"],
                "source_type": "transition",
                "transition_type": transition["type"],
                "distribution": distribution
            })

            model_interface["candidate_decision_variables"].append({
                "name": f"parameter_of_{transition['name']}",
                "source_type": "transition",
                "source": transition["name"],
                "variable_type": "stochastic_parameter",
                "current_distribution": distribution,
                "reason": "Timed transition has a stochastic distribution that can be varied in scenario experiments."
            })

    # ------------------------------------------------------------
    # Structure-derived KPIs and the bindable-parameter catalogue
    # ------------------------------------------------------------

    model_interface["candidate_kpis"].extend(derive_structural_kpis(metadata))
    model_interface["bindable_parameters"] = build_bindable_parameters(metadata)

    # ------------------------------------------------------------
    # Warnings
    # ------------------------------------------------------------

    if not model_interface["candidate_kpis"]:
        model_interface["warnings"].append(
            "No candidate KPIs were detected. The decision-maker must define KPIs manually."
        )

    if not model_interface["candidate_decision_variables"]:
        model_interface["warnings"].append(
            "No candidate decision variables were detected. The decision-maker must define alternatives manually."
        )

    return model_interface


# ============================================================
# Decision schema generator: Γ -> I_req
# ============================================================

def generate_decision_input_requirements(model_interface):
    schema = {
        "decision_problem": {
            "name": None,
            "description": None,
            "goal": None,
            "objective_type": "weighted_kpi"
        },
        "kpis": [],
        "decision_variables": [],
        "constraints": [],
        "experiment_settings": {
            "horizon": None,
            "time_unit": "hours",
            "warm_up": 0,
            "replications": None,
            "confidence_level": 0.95,
            "seed_strategy": "common_random_numbers"
        },
        "evaluation": {
            "ranking_method": "weighted_score",
            "normalize_kpis": True
        },
        "warnings": model_interface.get("warnings", [])
    }

    for kpi in model_interface["candidate_kpis"]:
        schema["kpis"].append({
            "name": kpi["name"],
            "source": kpi["source"],
            "source_type": kpi["source_type"],
            "aggregation": kpi["suggested_aggregation"],
            "direction": kpi["suggested_direction"],
            "weight": None,
            "selected": None,
            "requires_confirmation": True,
            "reason": kpi["reason"],
            # structure-derived KPIs carry their own evaluation fields
            **{key: kpi[key] for key in ("per_output", "weights", "wip_weights", "exit_places") if key in kpi}
        })

    # Decision alternatives are composed by the decision-maker from this catalogue.
    schema["bindable_parameters"] = model_interface.get("bindable_parameters", [])

    for variable in model_interface["candidate_decision_variables"]:
        item = {
            "name": variable["name"],
            "source": variable["source"],
            "source_type": variable["source_type"],
            "variable_type": variable["variable_type"],
            "selected": None,
            "requires_confirmation": True,
            "reason": variable["reason"]
        }

        if variable["variable_type"] == "integer":
            item["suggested_values"] = variable.get("suggested_values", [])
            item["selected_values"] = None

        elif variable["variable_type"] == "stochastic_parameter":
            item["current_distribution"] = variable.get("current_distribution")
            item["alternative_values"] = None

        elif variable["variable_type"] == "dimension_impact":
            item["dimension"] = variable.get("dimension")
            item["impact_type"] = variable.get("impact_type")
            item["current_value"] = variable.get("current_value")
            item["suggested_values"] = variable.get("suggested_values", [])
            item["selected_values"] = None

        schema["decision_variables"].append(item)

    return schema


# ============================================================
# Main pipeline
# ============================================================

def run_pipeline(mdpnml_path, output_dir="output"):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    spn_model, metadata = parse_mdpnml_to_mdspn_and_metadata(mdpnml_path)

    model_interface = extract_model_interface(metadata)

    decision_schema = generate_decision_input_requirements(model_interface)

    validation_report = validate_supported_mdpnml_spn_profile(
        metadata=metadata,
        model_interface=model_interface
    )

    metadata_path = output_dir / "model_metadata.json"
    interface_path = output_dir / "model_interface.json"
    schema_path = output_dir / "decision_input_requirements.json"
    validation_path = output_dir / "mdpnml_profile_validation.json"

    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    with open(interface_path, "w", encoding="utf-8") as f:
        json.dump(model_interface, f, indent=2)

    with open(schema_path, "w", encoding="utf-8") as f:
        json.dump(decision_schema, f, indent=2)

    with open(validation_path, "w", encoding="utf-8") as f:
        json.dump(validation_report, f, indent=2)

    print("\nGenerated files:")
    print(f"  - {metadata_path}")
    print(f"  - {interface_path}")
    print(f"  - {schema_path}")
    print(f"  - {validation_path}")

    return spn_model, metadata, model_interface, decision_schema, validation_report


if __name__ == "__main__":
    MDPNML_FILE = "examples/heatSeal_multi.mdpnml"
    run_pipeline(MDPNML_FILE)