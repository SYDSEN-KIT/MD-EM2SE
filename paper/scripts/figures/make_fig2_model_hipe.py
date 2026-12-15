"""Fig. 2: the soldering line as an MDSPN in MDPySPN notation, read from the MDPNML file.

Printed size: at most 7.16 in wide (the IEEE text width) with 8 pt Arial, so it is inserted at 100 %. It is drawn
10 times larger and the PDF is then scaled down, because Graphviz on Windows spaces small Arial text badly
(a gap after "w").
The shift and soldering-window calendar (the first 7 places and their transitions) is left out.
MDPySPN notation: tokens inside the places, names outside; inhibitor arcs end in a dot; each transition has one
stripe per dimension (time, Energy, Waste): the time stripe is white for a timed and black for an
immediate transition, every other stripe is white if the transition changes that dimension.

usage: python make_fig2_model_hipe.py <repo_root> <out_dir>
"""
import io
import os
import sys
from contextlib import redirect_stdout

import fitz  # PyMuPDF
import graphviz

repo, out = sys.argv[1], os.path.abspath(sys.argv[2])
sys.path.insert(0, os.path.join(repo, "dt_experiment_generator_mdpnml"))
os.chdir(repo)
from mdpnml_to_decision_schema import parse_mdpnml_to_mdspn_and_metadata  # noqa: E402

with redirect_stdout(io.StringIO()):
    _, md = parse_mdpnml_to_mdspn_and_metadata("examples/hipe_soldering_line.mdpnml")

CAL_T = {"t_shift_end", "t_shift_start", "t_win_open1", "t_win_close1", "t_win_open2", "t_win_close2",
         "t_win_new_day"}
CAL_P = {p["id"] for p in md["places"][:7]}
places = md["places"][7:]
transitions = [t for t in md["transitions"] if t["id"] not in CAL_T]
arcs = [a for a in md["arcs"] if not ({a["source"], a["target"]} & (CAL_P | CAL_T))]

S = 10                         # drawing scale; the PDF is scaled down by S at the end
FONT = 8 * S                   # 8 pt as printed
COL, ROW = 0.46 * S, 0.45 * S   # inches per grid step
R = 0.1 * S                    # place radius (in)
LINE = FONT * 1.2 / 72         # height of one text line (in)
SEG_W, SEG_H = 6 * S, 4 * S    # one stripe of a transition (pt)
PEN = 0.5 * S

T_LABEL = {
    "t_arrival": "job<BR/>arrival", "t_start_print": "start<BR/>printing", "t_print": "end<BR/>printing",
    "t_start_pp": "start<BR/>placing", "t_pp": "end<BR/>placing", "t_wake": "start<BR/>heating",
    "t_heat_up": "end heating", "t_start_solder": "start<BR/>soldering", "t_solder": "end<BR/>soldering",
    "t_idle_off": "switch off<BR/>after idle time", "t_window_off": "switch off<BR/>window closed",
    "t_oven_stop": "end switch-off", "t_start_insp": "start<BR/>inspection", "t_insp": "end<BR/>inspection",
    "t_pass": "pass", "t_to_rework": "to<BR/>rework", "t_scrap": "scrap", "t_start_rework": "start<BR/>rework",
    "t_rework": "end<BR/>rework",
}
P_LABEL = {
    "p_print_queue": "printing<BR/>queue", "p_printer_free": "printer free", "p_printing": "printing",
    "p_pp_queue": "placing<BR/>queue", "p_pp_free": "placer free", "p_placing": "placing",
    "p_oven_queue": "soldering<BR/>queue", "p_oven_off": "oven off", "p_oven_heating": "heating up",
    "p_oven_hot": "oven hot", "p_oven_stopping": "switching off", "p_soldering": "soldering",
    "p_insp_queue": "inspection<BR/>queue", "p_inspector_free": "inspector free",
    "p_inspecting": "inspecting", "p_insp_decision": "inspected", "p_rework_queue": "rework<BR/>queue",
    "p_rework_free": "rework station free", "p_in_rework": "in rework", "p_completed": "completed",
    "p_scrapped": "scrapped",
}

# grid positions (column, row); rows grow downwards
POS = {
    # main row: job flow up to soldering; free machines above
    "t_arrival": (0, 0), "p_print_queue": (1, 0), "t_start_print": (2, 0), "p_printing": (3, 0),
    "t_print": (4, 0), "p_pp_queue": (5, 0), "t_start_pp": (6, 0), "p_placing": (7, 0), "t_pp": (8, 0),
    "p_oven_queue": (9, 0), "t_start_solder": (11.5, 0), "p_soldering": (12.5, 0), "t_solder": (13.5, 0),
    "p_printer_free": (3, -1), "p_pp_free": (7, -1),
    # oven cycle above soldering: heat-up to hot, two ways to switch off, back to off
    "t_wake": (10, -1.1), "p_oven_heating": (10.8, -1.1), "t_heat_up": (11.6, -1.1), "p_oven_hot": (12.5, -1.1),
    "t_window_off": (11.9, -1.9), "t_idle_off": (13.1, -1.9), "p_oven_stopping": (12.5, -2.7),
    "t_oven_stop": (11.25, -2.7), "p_oven_off": (10, -2.7),
    # inspection below soldering, right to left
    "p_insp_queue": (13.5, 1.55), "t_start_insp": (12.5, 1.55), "p_inspecting": (11.5, 1.55),
    "t_insp": (10.5, 1.55), "p_inspector_free": (11.5, 2.5), "p_insp_decision": (9.5, 1.55),
    "t_pass": (8.5, 1.55), "p_completed": (7.5, 1.55), "t_scrap": (8.5, 2.3), "p_scrapped": (7.5, 2.3),
    # rework loop under inspection, back to the inspection queue
    "t_to_rework": (9.5, 3.65), "p_rework_queue": (10.5, 3.65), "t_start_rework": (11.5, 3.65),
    "p_in_rework": (12.5, 3.65), "t_rework": (13.5, 3.65), "p_rework_free": (12.5, 4.4),
}
# side of the name of a place / caption of a transition (default: below)
P_SIDE = {"p_printer_free": "above", "p_pp_free": "above", "p_oven_heating": "above", "p_oven_hot": "right",
          "p_oven_off": "left", "p_oven_stopping": "right", "p_soldering": "above", "p_insp_queue": "right",
          "p_inspecting": "above", "p_insp_decision": "above", "p_completed": "left", "p_scrapped": "left",
          "p_inspector_free": "below", "p_in_rework": "above", "p_rework_free": "right"}
T_SIDE = {"t_wake": "left", "t_solder": "right", "t_heat_up": "below", "t_idle_off": "right",
          "t_oven_stop": "above", "t_start_insp": "above", "t_pass": "above",
          "t_scrap": "below", "t_rework": "right"}

CAP_AT = {"t_window_off": (10.91, -2.2), "t_wake": (9.43, -1.1), "t_heat_up": (11.1, -0.6), "t_start_insp": (12.85, 0.92),
          "t_insp": (10.17, 2.22)}          # caption placed by hand

# inhibitor arc from the soldering queue to "switch off, window closed": straight up from the upper left of the queue,
# then right,
# into the side of the transition at the height of the line (waypoints in columns, rows)
EDGE_L = (SEG_W / 2 + S / 4) / 72 / COL          # half width of a transition (columns)
INHIB_ROUTE = [(9 - R / COL / 2 ** 0.5, -1.75), (POS["t_window_off"][0] - EDGE_L, -1.75)]
# two arcs between the same pair of nodes (the soldering queue is taken and given back by "start heating"):
# drawn as two arcs, each between its own ports, so that they do not overlap
PORTS = {("p_oven_queue", "t_wake"): ("ne", "sw"), ("t_wake", "p_oven_queue"): ("se", "e")}

DIMS = [d["name"] for d in md["dimensions"]]


def xy(n):
    c, r = POS[n]
    return c * COL, -r * ROW


def bar(colors):
    rows = "".join(f'<TR><TD WIDTH="{SEG_W}" HEIGHT="{SEG_H}" FIXEDSIZE="TRUE" BGCOLOR="{c}"></TD></TR>'
                   for c in colors)
    return (f'<TD PORT="b" WIDTH="{SEG_W + S // 2}" HEIGHT="{len(colors) * SEG_H + S // 2}" FIXEDSIZE="TRUE" BORDER="0" '
            f'CELLPADDING="0"><TABLE BORDER="0" CELLBORDER="{S // 2}" CELLSPACING="0" CELLPADDING="0">{rows}</TABLE></TD>')


def text_node(name, html, x, y):
    g.node(name, shape="plaintext", margin="0", width="0", height="0", pos=f"{x:.3f},{y:.3f}!",
           label=f'<<FONT POINT-SIZE="{FONT}">{html}</FONT>>')


g = graphviz.Digraph("mdspn", engine="neato", format="pdf")
g.attr(splines="false", margin="0", pad="{0.02 * S}", fontname="Arial", outputorder="edgesfirst")
g.attr("node", fontname="Arial", fontsize=str(FONT))
g.attr("edge", arrowsize=str(0.35 * S), penwidth=str(PEN))

for p in places:
    x, y = xy(p["id"])
    g.node(p["id"], shape="circle", width=f"{2 * R}", fixedsize="true", penwidth=str(0.6 * S), fontsize=str(6 * S),
           label="&#9679;" if p["initial_tokens"] == 1 else "", pos=f"{x:.3f},{y:.3f}!")
    text = P_LABEL[p["id"]]
    lines = text.count("<BR/>") + 1
    side = P_SIDE.get(p["id"], "below")
    w = max(len(s) for s in text.split("<BR/>")) * FONT * 0.55 / 72        # rough text width (in)
    if side in ("above", "below"):
        off = R + 0.03 * S + lines * LINE / 2
        text_node(f"lbl_{p['id']}", text, x, y + off if side == "above" else y - off)
    else:
        off = R + 0.04 * S + w / 2
        text_node(f"lbl_{p['id']}", text, x + off if side == "right" else x - off, y)

for t in transitions:
    x, y = xy(t["id"])
    changed = {d["name"] for d in t.get("impacted_dimensions", []) if float(d.get("impact_value", 1) or 0) != 0}
    colors = [("white" if t["type"] == "T" else "black") if n == "time" else
              ("white" if n in changed else "black") for n in DIMS]
    g.node(t["id"], shape="plaintext", margin="0", width="0", height="0", pos=f"{x:.3f},{y:.3f}!",
           label=f'<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0"><TR>{bar(colors)}</TR>'
                 f'</TABLE>>')
    cap = T_LABEL[t["id"]]
    lines = cap.count("<BR/>") + 1
    side = T_SIDE.get(t["id"], "below")
    if t["id"] in CAP_AT:
        c, r = CAP_AT[t["id"]]
        text_node(f"cap_{t['id']}", cap, c * COL, -r * ROW)
    elif side in ("above", "below"):
        off = (len(DIMS) * SEG_H / 2 + S) / 72 + 0.02 * S + lines * LINE / 2
        text_node(f"cap_{t['id']}", cap, x, y + off if side == "above" else y - off)
    else:
        w = max(len(s) for s in cap.split("<BR/>")) * FONT * 0.55 / 72
        off = (SEG_W / 2 + S) / 72 + 0.04 * S + w / 2
        text_node(f"cap_{t['id']}", cap, x + off if side == "right" else x - off, y)

trans = {t["id"] for t in transitions}
port = lambda n, c="": (f"{n}:b" if n in trans else n) + (f":{c}" if c else "")   # noqa: E731
for a in arcs:
    s, t = a["source"], a["target"]
    if a.get("type") == "inhibitor" and (s, t) == ("p_oven_queue", "t_window_off"):
        for i, (c, r) in enumerate(INHIB_ROUTE):
            g.node(f"wp{i}", shape="point", width="0", style="invis", pos=f"{c * COL:.3f},{-r * ROW:.3f}!")
        g.edge(port(s, "nw"), "wp0", arrowhead="none")        # straight up from the oven queue
        g.edge("wp0", "wp1", arrowhead="dot")                 # MDPySPN: inhibitor arcs end in a dot
    elif a.get("type") == "inhibitor":
        g.edge(port(s), port(t), arrowhead="dot")
    elif (s, t) in PORTS:
        cs, ct = PORTS[(s, t)]
        g.edge(port(s, cs), port(t, ct))
    else:
        g.edge(port(s), port(t))

# key: a transition with its stripes named, bottom left
names = {"time": "time (h)", "Energy": "Energy (kWh)", "Waste": "Waste"}
stripes = "".join(f'<TR><TD WIDTH="{SEG_W}" HEIGHT="{FONT + 2 * S}" FIXEDSIZE="TRUE" BORDER="{S // 2}" BGCOLOR="white"></TD>'
                  f'<TD ALIGN="LEFT" HEIGHT="{FONT + 2 * S}"><FONT POINT-SIZE="{FONT}"> {names.get(n, n)}</FONT></TD></TR>'
                  for n in DIMS)
g.node("key", shape="plaintext", margin="0", pos=f"{1.3 * COL:.3f},{2.2 * ROW:.3f}!",
       label=f'<<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="0">{stripes}</TABLE>>')

os.makedirs(out, exist_ok=True)
big = g.render(os.path.join(out, "fig2_model_hipe_big"), cleanup=True)
src = fitz.open(big)
r = src[0].rect
doc = fitz.open()
page = doc.new_page(width=r.width / S, height=r.height / S)     # scale down to the printed size
page.show_pdf_page(page.rect, src, 0)
doc.save(os.path.join(out, "fig2_model_hipe.pdf"))
page.get_pixmap(dpi=600).save(os.path.join(out, "fig2_model_hipe.png"))
print(f"{page.rect.width / 72:.2f} x {page.rect.height / 72:.2f} in")
doc.close()
src.close()
os.remove(big)
