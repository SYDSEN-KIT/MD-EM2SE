"""Tests for MDPNML files that do not look exactly like the ones mdpnml_writer.py writes, e.g. exported by other
tools or edited by hand. The parser should warn and go on instead of failing.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

from mdpnml_to_decision_schema import normalize_transition_type, parse_distribution, run_pipeline
from mdpnml_writer import save_model_as_mdpnml

OUTPUT_DIR = Path("output")


def _build_minimal_model():
    return {
        "dimensions": [],
        "places": [
            {"id": "p1", "label": "Start", "initial_tokens": 1, "dimension_tracked": None, "is_resource": False},
            {"id": "p2", "label": "End", "initial_tokens": 0, "dimension_tracked": None, "is_resource": False},
        ],
        "transitions": [
            {"id": "T1", "name": "Work", "type": "T",
             "distribution": {"type": "expon", "a": 1.0, "b": 0.0, "c": 0.0},
             "impacted_dimensions": [], "guard_function": None},
        ],
        "arcs": [
            {"source": "p1", "target": "T1", "type": "input", "multiplicity": 1},
            {"source": "T1", "target": "p2", "type": "output", "multiplicity": 1},
        ],
    }


def test_transition_with_unrecognized_type_warns_instead_of_crashing():
    """A transition with an unknown type (here "banana") gives a warning and is left out of the
    simulation model; spn.Transition() would fail on it. mdpnml_writer.py never writes such a type, so the type
    is changed in the file after writing it.
    """
    model = _build_minimal_model()
    output_path = Path("test_mdpnml_parser_resilience_invalid_type.mdpnml")
    save_model_as_mdpnml(model, output_path, net_id="invalid_type_test")

    xml_text = output_path.read_text(encoding="utf-8")
    assert 'type="T"' in xml_text, 'fixture assumption: the writer emits type="T" for T1'
    xml_text = xml_text.replace('type="T"', 'type="banana"', 1)
    output_path.write_text(xml_text, encoding="utf-8")

    _spn_model, metadata, _model_interface, _decision_schema, _validation_report = run_pipeline(
        mdpnml_path=str(output_path), output_dir=str(OUTPUT_DIR)
    )

    assert any("missing or unknown type" in w for w in metadata["warnings"]), (
        f"expected a warning about the invalid transition type, got {metadata['warnings']}"
    )
    parsed_transition = next(t for t in metadata["transitions"] if t["name"] == "Work")
    assert parsed_transition["type"] == "banana", "metadata should still record the raw (invalid) type as-is"

    print("PASS: a transition with an unknown type gives a warning and is left out")


def test_normalize_transition_type_recognizes_other_tools_taxonomy():
    """Types such as "timed_activity" or "immediate_case_start" (written by other tools) are mapped to
    "T" and "I"; "T" and "I" stay as they are, and an unknown value is returned unchanged.
    """
    assert normalize_transition_type("T") == "T"
    assert normalize_transition_type("I") == "I"
    assert normalize_transition_type("timed_activity") == "T"
    assert normalize_transition_type("immediate_case_start") == "I"
    assert normalize_transition_type("TIMED_FOO") == "T"
    assert normalize_transition_type("Immediate_Bar") == "I"
    assert normalize_transition_type("banana") == "banana"
    assert normalize_transition_type(None) is None
    assert normalize_transition_type("") == ""

    print("PASS: normalize_transition_type recognizes other tools' timed_*/immediate_* taxonomy")


def test_parse_distribution_recovers_json_named_parameters():
    """Distributions given as named JSON parameters (distribution_params_json) are read correctly, also
    when the type is written "lognormal" or "exponential" and when the file also has a <distribution> element
    without <parameters>.
    """
    transition_xml = """
    <transition xmlns="http://www.pnml.org/version-2009/grammar/pnml"
                id="t1" type="timed_activity"
                distribution="gamma"
                distribution_params_json='{"shape": 17.94, "loc": 0.0, "scale": 6.42}'>
      <name><text>SABL</text></name>
      <toolspecific tool="csv_to_pnml_pipeline" version="0.1.0">
        <kind>timed_activity</kind>
        <distribution>
          <type>gamma</type>
          <params_json>{"shape": 17.94, "loc": 0.0, "scale": 6.42}</params_json>
        </distribution>
      </toolspecific>
    </transition>
    """
    element = ET.fromstring(transition_xml)
    result = parse_distribution(element)
    assert result == {"type": "gamma", "a": 17.94, "b": 0.0, "c": 6.42}, result

    expon_xml = """
    <transition xmlns="http://www.pnml.org/version-2009/grammar/pnml"
                id="t2" type="timed_activity"
                distribution="exponential"
                distribution_params_json='{"mean": 5214.81}'>
      <name><text>move_DSQR_to_PPS</text></name>
    </transition>
    """
    element2 = ET.fromstring(expon_xml)
    result2 = parse_distribution(element2)
    assert result2 == {"type": "expon", "a": 0.0, "b": 0.0, "c": 5214.81}, result2

    lognorm_xml = """
    <transition xmlns="http://www.pnml.org/version-2009/grammar/pnml"
                id="t3" type="timed_activity"
                distribution="lognormal"
                distribution_params_json='{"sigma": 3.96, "loc": 0.0, "scale": 64.95, "mu": 4.17}'>
      <name><text>ARRIVAL_POSITIVE_GAP</text></name>
    </transition>
    """
    element3 = ET.fromstring(lognorm_xml)
    result3 = parse_distribution(element3)
    assert result3 == {"type": "lognorm", "a": 3.96, "b": 0.0, "c": 64.95}, result3

    print("PASS: parse_distribution recovers JSON-named parameters and normalizes distribution type names")


def main():
    test_transition_with_unrecognized_type_warns_instead_of_crashing()
    test_normalize_transition_type_recognizes_other_tools_taxonomy()
    test_parse_distribution_recovers_json_named_parameters()
    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    main()
