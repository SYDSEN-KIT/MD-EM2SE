"""
Round-trip test for mdpnml_writer.py.

Uses a minimal parser that mirrors the extraction logic of
mdpnml_to_decision_schema.py (namespace-tolerant lookups, nested
distribution style, nested/attribute weight, impactedDimensions,
dimensionTracked, initialMarking, arc inscriptions).
"""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from mdpnml_writer import model_to_mdpnml_string, save_model_as_mdpnml

NS = {"pnml": "http://www.pnml.org/version-2009/grammar/pnml"}


def find_elements(root, tag):
    found = root.findall(f".//pnml:{tag}", NS)
    if not found:
        found = root.findall(f".//{tag}")
    return found


def get_text(element, path, default=None):
    node = element.find(path, NS)
    if node is None:
        node = element.find(path.replace("pnml:", ""))
    if node is not None and node.text is not None:
        return node.text.strip()
    return default


def get_name_text(element, default=None):
    return get_text(element, "pnml:name/pnml:text", default=default)


def parse_distribution(element):
    dist_elem = element.find(".//pnml:distribution", NS)
    if dist_elem is None:
        dist_elem = element.find(".//distribution")

    if dist_elem is not None:
        dist_type = get_text(dist_elem, "pnml:type")
        params = dist_elem.find("pnml:parameters", NS)
        if params is None:
            params = dist_elem.find("parameters")

        def param(name):
            if params is None:
                return 0.0
            value = get_text(params, f"pnml:{name}")
            return float(value) if value is not None else 0.0

        return {"type": dist_type, "a": param("a"), "b": param("b"), "c": param("c")}

    weight_elem = element.find(".//pnml:weight", NS)
    if weight_elem is None:
        weight_elem = element.find(".//weight")
    if weight_elem is not None and weight_elem.text is not None:
        return {"type": "weight", "a": float(weight_elem.text), "b": 0.0, "c": 0.0}

    attr_weight = element.get("weight")
    if attr_weight is not None:
        return {"type": "weight", "a": float(attr_weight), "b": 0.0, "c": 0.0}

    return None


def parse_impacted_dimensions(element):
    impacts = []
    for impact in find_elements(element, "impactedDimension"):
        impacts.append(
            {
                "name": impact.get("name"),
                "impact_type": get_text(impact, "pnml:impactType"),
                "impact_value": float(get_text(impact, "pnml:impactValue", default="0")),
            }
        )
    return impacts


def parse_mdpnml(path):
    tree = ET.parse(path)
    root = tree.getroot()

    model = {"dimensions": [], "places": [], "transitions": [], "arcs": []}

    for dim in find_elements(root, "dimension"):
        name = dim.get("name")
        if name:
            model["dimensions"].append({"name": name})

    for place in find_elements(root, "place"):
        marking = get_text(place, "pnml:initialMarking/pnml:text", default="0")
        model["places"].append(
            {
                "id": place.get("id"),
                "label": get_name_text(place, default=place.get("id")),
                "initial_tokens": int(float(marking)),
                "dimension_tracked": place.get("dimensionTracked"),
            }
        )

    for transition in find_elements(root, "transition"):
        model["transitions"].append(
            {
                "id": transition.get("id"),
                "name": get_name_text(transition, default=transition.get("id")),
                "type": transition.get("type"),
                "distribution": parse_distribution(transition),
                "impacted_dimensions": parse_impacted_dimensions(transition),
            }
        )

    for arc in find_elements(root, "arc"):
        multiplicity = get_text(arc, "pnml:inscription/pnml:text", default="1")
        model["arcs"].append(
            {
                "source": arc.get("source"),
                "target": arc.get("target"),
                "type": arc.get("type"),
                "multiplicity": int(float(multiplicity)),
            }
        )

    return model


def main():
    original = parse_mdpnml(str(Path(__file__).resolve().parents[2] / "examples" / "heatSeal_multi.mdpnml"))

    save_model_as_mdpnml(original, "roundtrip_output.mdpnml", net_id="heatSeal_multi")
    reparsed = parse_mdpnml("roundtrip_output.mdpnml")

    original_json = json.dumps(original, sort_keys=True, indent=2)
    reparsed_json = json.dumps(reparsed, sort_keys=True, indent=2)

    if original_json == reparsed_json:
        print("ROUND TRIP OK: parsed model identical after write + re-parse.")
    else:
        print("ROUND TRIP FAILED. Diff:")
        for line_a, line_b in zip(original_json.splitlines(), reparsed_json.splitlines()):
            if line_a != line_b:
                print(f"- {line_a}")
                print(f"+ {line_b}")

    # Structural edit test: add a place, a transition, and arcs, then round-trip.
    edited = json.loads(original_json)
    edited["places"].append(
        {"id": "p4", "label": "Quality check buffer", "initial_tokens": 0, "dimension_tracked": None}
    )
    edited["transitions"].append(
        {
            "id": "T4",
            "name": "Quality inspection",
            "type": "T",
            "distribution": {"type": "norm", "a": 2.0, "b": 0.5, "c": 0.0},
            "impacted_dimensions": [
                {"name": "Energy", "impact_type": "fixed", "impact_value": 1.5}
            ],
        }
    )
    edited["arcs"].append({"source": "p3", "target": "T4", "type": "input", "multiplicity": 1})
    edited["arcs"].append({"source": "T4", "target": "p4", "type": "output", "multiplicity": 1})

    save_model_as_mdpnml(edited, "edited_output.mdpnml", net_id="heatSeal_multi_edited")
    reparsed_edited = parse_mdpnml("edited_output.mdpnml")

    if json.dumps(edited, sort_keys=True) == json.dumps(reparsed_edited, sort_keys=True):
        print("STRUCTURAL EDIT ROUND TRIP OK: added place/transition/arcs survive.")
    else:
        print("STRUCTURAL EDIT ROUND TRIP FAILED.")

    print("\n--- Generated MDPNML (edited model) ---\n")
    print(model_to_mdpnml_string(edited, net_id="heatSeal_multi_edited"))


if __name__ == "__main__":
    main()
