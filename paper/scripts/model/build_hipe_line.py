"""HIPE soldering line: screen printer -> pick-and-place -> soldering oven -> inspection (rework / scrap).

Measured on the HIPE data set (electronics production at KIT, Oct-Dec 2017, 5 s smart-meter readings):
  * soldering oven: energy per session E = 1.11 kWh + 1.05 kW x hours switched on (fitted on Oct-Nov,
    tested on Dec). Modelled as a 10-min heat-up that carries the whole switch-on cost
    (1.11 + 1.05 x 10/60 = 1.29 kWh, i.e. 7.7 kW, the measured heat-up peak), then 1.05 kW while hot
    (holding temperature and soldering are not separable in the data), 0 kW when switched off.
    The heat-up spike alone is about 0.92 kWh; the rest of the 1.11 kWh is drawn while the oven settles.
  * screen printer about 0.33 kW and pick-and-place about 0.21 kW whenever the line is working;
    both stay on for the whole working day, so together they are a 0.54 kW base load of the shift
  * working day about 07:00-16:00 on production days
Assumed (HIPE has no job data): job arrivals, processing times, inspection outcomes, rework power.

Oven operating policy (the decision) is set through model parameters only:
  * soldering windows: the oven may only be heated while a soldering window is open. A ring of five
    deterministic phases per day (before window 1, window 1, between, window 2, after) defines the windows;
    with one window open the whole working day this is "heat on demand".
  * idle time before the oven is switched off (det timeout; 1e9 = only at the end of the window).
Outside the windows, a hot idle oven with no boards waiting is switched off.

usage: python build_hipe_line.py <out.mdpnml>
"""
import sys
import xml.etree.ElementTree as ET

NS = "http://www.pnml.org/version-2009/grammar/pnml"
ET.register_namespace("", NS)
q = lambda t: f"{{{NS}}}{t}"

HOLD_KW, SWITCH_ON_KWH, HEAT_H = 1.05, 1.11, 10 / 60   # session fit E = 1.11 kWh + 1.05 kW x hours on
HEAT_KW = (SWITCH_ON_KWH + HOLD_KW * HEAT_H) / HEAT_H   # 7.71 kW, so a session uses exactly the fitted energy
BASE_KW = 0.33 + 0.21          # screen printer + pick-and-place, on during the shift
SHIFT_H = 9.0
JOBS_PER_DAY = 2.0             # calibrated demand (calibration_table.py); the demand sweep changes it by an option
# default windows = heat on demand during the working day 07:00-18:00
WINDOW_PHASES = [("t_win_open1", "Open first soldering window", 0.001),
                 ("t_win_close1", "Close first soldering window", 11.0),
                 ("t_win_open2", "Open second soldering window", 0.001),
                 ("t_win_close2", "Close second soldering window", 0.001),
                 ("t_win_new_day", "Start next soldering day", 24.0 - 11.003)]

root = ET.Element(q("pnml"))
net = ET.SubElement(root, q("net"), id="hipe_soldering_line",
                    type="http://www.pnml.org/version-2009/grammar/ptnet")
ET.SubElement(ET.SubElement(net, q("name")), q("text")).text = (
    "HIPE soldering line: screen printer, pick-and-place, soldering oven, inspection and rework")
page = ET.SubElement(net, q("page"), id="page0")
dims = ET.SubElement(page, q("dimensions"))
# Heat-ups are not a dimension: they are counted as firings of t_heat_up (an event-count KPI).
for d in ("time", "Energy", "Waste"):
    ET.SubElement(dims, q("dimension"), name=d)

places = [
    ("p_shift_on", "Shift active", 1, None), ("p_shift_off", "Shift over", 0, None),
    ("p_win_a", "Before first soldering window", 1, None), ("p_win_b", "First soldering window open", 0, None),
    ("p_win_c", "Between soldering windows", 0, None), ("p_win_d", "Second soldering window open", 0, None),
    ("p_win_e", "After soldering windows", 0, None),
    ("p_print_queue", "Job waiting for screen printing", 0, None),
    ("p_printer_free", "Screen printer free", 1, None),
    ("p_printing", "Job in screen printing", 0, None),
    ("p_pp_queue", "Job waiting for pick-and-place", 0, None),
    ("p_pp_free", "Pick-and-place unit free", 1, None),
    ("p_placing", "Job in pick-and-place", 0, None),
    ("p_oven_queue", "Boards waiting for soldering", 0, None),
    ("p_oven_off", "Soldering oven switched off", 1, "Energy"),
    ("p_oven_heating", "Soldering oven heating up", 0, None),
    ("p_oven_hot", "Soldering oven hot and idle", 0, "Energy"),
    ("p_oven_stopping", "Soldering oven switching off", 0, None),
    ("p_soldering", "Boards in soldering oven", 0, None),
    ("p_insp_queue", "Boards waiting for inspection", 0, None),
    ("p_inspector_free", "Inspection worker available", 1, None),
    ("p_inspecting", "Boards in inspection", 0, None),
    ("p_insp_decision", "Inspection decision point", 0, None),
    ("p_rework_queue", "Boards waiting for rework", 0, None),
    ("p_rework_free", "Rework station free", 1, None),
    ("p_in_rework", "Boards in manual rework", 0, None),
    ("p_completed", "Completed jobs", 0, None),
    ("p_scrapped", "Scrapped jobs", 0, None),
]
for pid, label, m, dim in places:
    p = ET.SubElement(page, q("place"), id=pid)
    if dim:
        p.set("dimensionTracked", dim)
    ET.SubElement(ET.SubElement(p, q("name")), q("text")).text = label
    ET.SubElement(ET.SubElement(p, q("initialMarking")), q("text")).text = str(m)


def transition(tid, label, ttype, dist=None, weight=None, impacts=()):
    t = ET.SubElement(page, q("transition"), id=tid, type=ttype)
    ET.SubElement(ET.SubElement(t, q("name")), q("text")).text = label
    if ttype == "I":
        ET.SubElement(t, q("weight")).text = f"{weight:g}"
    else:
        kind, a, b, c = dist
        d = ET.SubElement(t, q("distribution"))
        ET.SubElement(d, q("type")).text = kind
        pr = ET.SubElement(d, q("parameters"))
        for k, v in (("a", a), ("b", b), ("c", c)):
            ET.SubElement(pr, q(k)).text = f"{v:g}"
    if impacts:
        block = ET.SubElement(t, q("impactedDimensions"))
        for dim, kind, value in impacts:
            x = ET.SubElement(block, q("impactedDimension"), name=dim)
            ET.SubElement(x, q("impactType")).text = kind
            ET.SubElement(x, q("impactValue")).text = f"{value:g}"


# Distribution parameters (a, b, c) follow MDPySPN's SciPy argument order (components/RNGFactory.py):
#   det: a = delay;  expon: loc = a, scale = b (mean b);
#   triang: shape = a, loc = b, scale = c, i.e. min = b, most likely = b + a*c, max = b + c (hours).
# The processing times below are therefore (min / most likely / max): screen printing 0.4 / 0.48 / 1.2,
# pick-and-place 1.0 / 2.0 / 3.0, soldering 0.4 / 0.56 / 1.2, inspection 0.2 / 0.24 / 0.6, rework 0.5 / 0.7 / 1.5.
det = lambda h: ("det", h, 0.0, 0.0)
transition("t_shift_end", "Shift ends", "T", det(SHIFT_H), impacts=[("Energy", "rate", BASE_KW)])
transition("t_shift_start", "Shift starts", "T", det(24.0 - SHIFT_H))
for tid, label, h in WINDOW_PHASES:
    transition(tid, label, "T", det(h))
transition("t_arrival", "Job arrival", "T", ("expon", 0.0, SHIFT_H / JOBS_PER_DAY, 0.0))
transition("t_start_print", "Start screen printing", "I", weight=1)
transition("t_print", "Screen printing", "T", ("triang", 0.1, 0.4, 0.8))
transition("t_start_pp", "Start pick-and-place", "I", weight=1)
transition("t_pp", "Pick-and-place", "T", ("triang", 0.5, 1.0, 2.0))
transition("t_wake", "Heat oven for waiting boards", "I", weight=1, impacts=[("Energy", "rate", 0.0)])
transition("t_heat_up", "Oven heat-up", "T", det(HEAT_H),
           impacts=[("Energy", "rate", HEAT_KW)])
transition("t_start_solder", "Start soldering", "I", weight=1, impacts=[("Energy", "rate", HOLD_KW)])
transition("t_solder", "Reflow soldering", "T", ("triang", 0.2, 0.4, 0.8), impacts=[("Energy", "rate", HOLD_KW)])
transition("t_idle_off", "Switch off oven after idle time", "T", det(1.0e9), impacts=[("Energy", "rate", HOLD_KW)])
transition("t_window_off", "Switch off oven outside soldering window", "I", weight=1,
           impacts=[("Energy", "rate", HOLD_KW)])
# the switch-off passes through a short timed step: an immediate transition that puts a token directly into a
# dimension-tracked place triggers MDPySPN's DoT branch, which charges the input place from a stale entry time
transition("t_oven_stop", "Oven switch-off", "T", det(0.001))
transition("t_start_insp", "Start inspection", "I", weight=1)
transition("t_insp", "Inspection", "T", ("triang", 0.1, 0.2, 0.4))
transition("t_pass", "Pass inspection", "I", weight=94)
transition("t_to_rework", "Send boards to rework", "I", weight=5)
transition("t_scrap", "Scrap defective boards", "I", weight=1, impacts=[("Waste", "fixed", 1.0)])
transition("t_start_rework", "Start manual rework", "I", weight=1)
transition("t_rework", "Manual rework", "T", ("triang", 0.2, 0.5, 1.0), impacts=[("Energy", "rate", 0.1)])

arcs = [
    ("p_shift_on", "t_shift_end", "input"), ("t_shift_end", "p_shift_off", "output"),
    ("p_shift_off", "t_shift_start", "input"), ("t_shift_start", "p_shift_on", "output"),
    ("p_win_a", "t_win_open1", "input"), ("t_win_open1", "p_win_b", "output"),
    ("p_win_b", "t_win_close1", "input"), ("t_win_close1", "p_win_c", "output"),
    ("p_win_c", "t_win_open2", "input"), ("t_win_open2", "p_win_d", "output"),
    ("p_win_d", "t_win_close2", "input"), ("t_win_close2", "p_win_e", "output"),
    ("p_win_e", "t_win_new_day", "input"), ("t_win_new_day", "p_win_a", "output"),
    # jobs are released only during the shift; released jobs are finished the same day
    ("t_arrival", "p_print_queue", "output"), ("p_shift_off", "t_arrival", "inhibitor"),
    ("p_print_queue", "t_start_print", "input"), ("p_printer_free", "t_start_print", "input"),
    ("t_start_print", "p_printing", "output"),
    ("p_printing", "t_print", "input"), ("t_print", "p_pp_queue", "output"), ("t_print", "p_printer_free", "output"),
    ("p_pp_queue", "t_start_pp", "input"), ("p_pp_free", "t_start_pp", "input"),
    ("t_start_pp", "p_placing", "output"),
    ("p_placing", "t_pp", "input"), ("t_pp", "p_oven_queue", "output"), ("t_pp", "p_pp_free", "output"),
    # oven: heated only for waiting boards and only while a soldering window is open
    ("p_oven_off", "t_wake", "input"), ("p_oven_queue", "t_wake", "input"),
    ("t_wake", "p_oven_queue", "output"), ("t_wake", "p_oven_heating", "output"),
    ("p_win_a", "t_wake", "inhibitor"), ("p_win_c", "t_wake", "inhibitor"), ("p_win_e", "t_wake", "inhibitor"),
    ("p_oven_heating", "t_heat_up", "input"), ("t_heat_up", "p_oven_hot", "output"),
    ("p_oven_queue", "t_start_solder", "input"), ("p_oven_hot", "t_start_solder", "input"),
    ("t_start_solder", "p_soldering", "output"),
    ("p_soldering", "t_solder", "input"), ("t_solder", "p_insp_queue", "output"), ("t_solder", "p_oven_hot", "output"),
    ("p_oven_hot", "t_idle_off", "input"), ("t_idle_off", "p_oven_stopping", "output"),
    ("p_oven_hot", "t_window_off", "input"), ("t_window_off", "p_oven_stopping", "output"),
    ("p_oven_stopping", "t_oven_stop", "input"), ("t_oven_stop", "p_oven_off", "output"),
    ("p_win_b", "t_window_off", "inhibitor"), ("p_win_d", "t_window_off", "inhibitor"),
    ("p_oven_queue", "t_window_off", "inhibitor"),
    # inspection, rework, scrap
    ("p_insp_queue", "t_start_insp", "input"), ("p_inspector_free", "t_start_insp", "input"),
    ("t_start_insp", "p_inspecting", "output"),
    ("p_inspecting", "t_insp", "input"), ("t_insp", "p_insp_decision", "output"),
    ("t_insp", "p_inspector_free", "output"),
    ("p_insp_decision", "t_pass", "input"), ("t_pass", "p_completed", "output"),
    ("p_insp_decision", "t_to_rework", "input"), ("t_to_rework", "p_rework_queue", "output"),
    ("p_insp_decision", "t_scrap", "input"), ("t_scrap", "p_scrapped", "output"),
    ("p_rework_queue", "t_start_rework", "input"), ("p_rework_free", "t_start_rework", "input"),
    ("t_start_rework", "p_in_rework", "output"),
    ("p_in_rework", "t_rework", "input"), ("t_rework", "p_insp_queue", "output"),
    ("t_rework", "p_rework_free", "output"),
]
for k, (s, t, kind) in enumerate(arcs, 1):
    a = ET.SubElement(page, q("arc"), id=f"a{k}", source=s, target=t, type=kind)
    ET.SubElement(ET.SubElement(a, q("inscription")), q("text")).text = "1"

tree = ET.ElementTree(root)
ET.indent(tree, space="  ")
tree.write(sys.argv[1], encoding="UTF-8", xml_declaration=True)
print("written", sys.argv[1])
