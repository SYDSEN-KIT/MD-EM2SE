"""Write a model dictionary to an MDPNML file that parse_mdpnml_to_mdspn_and_metadata reads back unchanged.

The dictionary has the structure of the parser's `metadata`:

{
  "dimensions":  [{"name": "time"}, {"name": "Energy"}, ...],
  "places": [
      {"id": "p1", "label": "...", "initial_tokens": 1,
       "dimension_tracked": "Energy" | None,
       "is_resource": True | False},
      ...
  ],
  "transitions": [
      {"id": "T1", "name": "...", "type": "T" | "I",
       "distribution": {"type": "expon", "a": 1.5, "b": 0.0, "c": 0.0} | None,
       "impacted_dimensions": [
           {"name": "Energy", "impact_type": "rate", "impact_value": 10.0},
           ...
       ],
       "guard_function": {"dimension": "Battery.AGV1", "operator": "less_than",
                           "threshold": 20.0} | None},
      ...
  ],
  "arcs": [
      {"source": "p1", "target": "T2", "type": "input" | "output" | "inhibitor",
       "multiplicity": 1},
      ...
  ]
}

How the elements are written:
- namespace http://www.pnml.org/version-2009/grammar/pnml;
- distributions nested: <distribution><type>expon</type><parameters><a>1.5</a>...</parameters></distribution>,
  only parameters that are not None (the parser reads missing ones as 0.0);
- weights of immediate transitions as <weight>0.7</weight> (from {"type": "weight", "a": 0.7, ...});
- dimensionTracked and isResource="true" as attributes of <place>;
- the arc type as attribute type="input|output|inhibitor", the multiplicity as
  <inscription><text>n</text></inscription>.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from xml.dom import minidom

PNML_NAMESPACE = "http://www.pnml.org/version-2009/grammar/pnml"


# ------------------------------------------------------------
# Small helpers
# ------------------------------------------------------------

def _format_number(value):
    """Write integers without trailing .0, floats compactly."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number == int(number):
        return str(int(number))
    return repr(number)


def _sub_with_text(parent, tag, text):
    element = ET.SubElement(parent, tag)
    element.text = text
    return element


def _name_block(parent, text):
    name_element = ET.SubElement(parent, "name")
    _sub_with_text(name_element, "text", str(text))


# ------------------------------------------------------------
# Element writers
# ------------------------------------------------------------

def _write_dimensions(page, dimensions):
    if not dimensions:
        return

    dims_element = ET.SubElement(page, "dimensions")

    for dimension in dimensions:
        if isinstance(dimension, dict):
            name = dimension.get("name")
        else:
            name = dimension

        if not name:
            continue

        ET.SubElement(dims_element, "dimension", {"name": str(name)})


def _write_place(page, place):
    attributes = {"id": str(place["id"])}

    dimension_tracked = place.get("dimension_tracked")
    if dimension_tracked:
        attributes["dimensionTracked"] = str(dimension_tracked)

    if place.get("is_resource"):
        attributes["isResource"] = "true"

    place_element = ET.SubElement(page, "place", attributes)

    _name_block(place_element, place.get("label", place["id"]))

    initial_tokens = place.get("initial_tokens")
    if initial_tokens is None:
        initial_tokens = 0

    marking_element = ET.SubElement(place_element, "initialMarking")
    _sub_with_text(marking_element, "text", str(int(initial_tokens)))


def _write_distribution(transition_element, distribution):
    """Writes either a nested <distribution> block or a nested <weight>."""
    if distribution is None:
        return

    dist_type = distribution.get("type")

    if dist_type == "weight":
        weight_value = distribution.get("a")
        if weight_value is not None:
            _sub_with_text(
                transition_element, "weight", _format_number(weight_value)
            )
        return

    dist_element = ET.SubElement(transition_element, "distribution")
    _sub_with_text(dist_element, "type", str(dist_type))

    parameters_element = ET.SubElement(dist_element, "parameters")

    for parameter_name in ("a", "b", "c", "d"):
        value = distribution.get(parameter_name)
        if value is None:
            continue
        _sub_with_text(parameters_element, parameter_name, _format_number(value))


def _write_impacted_dimensions(transition_element, impacted_dimensions):
    if not impacted_dimensions:
        return

    container = ET.SubElement(transition_element, "impactedDimensions")

    for impact in impacted_dimensions:
        name = impact.get("name")
        if not name:
            continue

        impact_element = ET.SubElement(
            container, "impactedDimension", {"name": str(name)}
        )

        impact_type = impact.get("impact_type") or impact.get("impactType") or "fixed"
        impact_value = impact.get("impact_value")
        if impact_value is None:
            impact_value = impact.get("impactValue")

        _sub_with_text(impact_element, "impactType", str(impact_type))

        if impact_value is not None:
            _sub_with_text(impact_element, "impactValue", _format_number(impact_value))


def _write_guard_function(transition_element, guard_function):
    """Write <guardFunction><dimension/><operator/><threshold/></guardFunction>, a fixed comparison
    (see mdpnml_to_decision_schema.GUARD_OPERATORS).
    """
    if not guard_function:
        return

    dimension_name = guard_function.get("dimension")
    operator = guard_function.get("operator")
    threshold = guard_function.get("threshold")

    if not dimension_name or not operator or threshold is None:
        return

    guard_element = ET.SubElement(transition_element, "guardFunction")
    _sub_with_text(guard_element, "dimension", str(dimension_name))
    _sub_with_text(guard_element, "operator", str(operator))
    _sub_with_text(guard_element, "threshold", _format_number(threshold))


def _write_transition(page, transition):
    attributes = {
        "id": str(transition["id"]),
        "type": str(transition.get("type") or "T"),
    }

    transition_element = ET.SubElement(page, "transition", attributes)

    _name_block(transition_element, transition.get("name", transition["id"]))

    _write_distribution(transition_element, transition.get("distribution"))
    _write_impacted_dimensions(
        transition_element, transition.get("impacted_dimensions")
    )
    _write_guard_function(transition_element, transition.get("guard_function"))


def _write_arc(page, arc, index):
    arc_id = arc.get("id") or f"a{index}"

    attributes = {
        "id": str(arc_id),
        "source": str(arc["source"]),
        "target": str(arc["target"]),
    }

    arc_type = arc.get("type")
    if arc_type:
        attributes["type"] = str(arc_type)

    arc_element = ET.SubElement(page, "arc", attributes)

    multiplicity = arc.get("multiplicity")
    if multiplicity is None:
        multiplicity = 1

    inscription_element = ET.SubElement(arc_element, "inscription")
    _sub_with_text(inscription_element, "text", str(int(multiplicity)))


# ------------------------------------------------------------
# Public API
# ------------------------------------------------------------

def model_to_mdpnml_string(model, net_id="edited_model", pretty=True):
    """
    Serialize an editable model dict to an MDPNML XML string.

    The output round-trips through parse_mdpnml_to_mdspn_and_metadata:
    parsing the produced string yields the same places, transitions, arcs,
    dimensions, distributions, weights, and dimension impacts.
    """
    ET.register_namespace("", PNML_NAMESPACE)

    pnml_root = ET.Element("pnml", {"xmlns": PNML_NAMESPACE})
    net_element = ET.SubElement(
        pnml_root,
        "net",
        {
            "id": str(net_id),
            "type": "http://www.pnml.org/version-2009/grammar/ptnet",
        },
    )
    page_element = ET.SubElement(net_element, "page", {"id": "page0"})

    _write_dimensions(page_element, model.get("dimensions", []))

    for place in model.get("places", []):
        _write_place(page_element, place)

    for transition in model.get("transitions", []):
        _write_transition(page_element, transition)

    for index, arc in enumerate(model.get("arcs", []), start=1):
        _write_arc(page_element, arc, index)

    raw = ET.tostring(pnml_root, encoding="unicode")

    if not pretty:
        return '<?xml version="1.0" encoding="UTF-8"?>\n' + raw

    parsed = minidom.parseString(raw)
    pretty_xml = parsed.toprettyxml(indent="  ")

    # minidom adds its own declaration; keep it but drop blank lines.
    lines = [line for line in pretty_xml.splitlines() if line.strip()]
    return "\n".join(lines) + "\n"


def save_model_as_mdpnml(model, path, net_id="edited_model"):
    xml_string = model_to_mdpnml_string(model, net_id=net_id)
    with open(path, "w", encoding="utf-8") as file:
        file.write(xml_string)
    return path
