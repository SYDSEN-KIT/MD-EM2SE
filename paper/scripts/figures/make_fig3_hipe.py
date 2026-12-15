"""Fig. 3: (a) soldering-oven power on one day of HIPE, (b) energy per oven session, fitted on Oct-Nov and tested on Dec.

usage: python make_fig3_hipe.py <SolderingOven.csv> <oven_sessions.csv> <out_dir>
"""
import sys, pandas as pd, numpy as np
from scipy import stats
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
oven_csv, sessions_csv, out = sys.argv[1], sys.argv[2], sys.argv[3]
TEXT, MUTED, GRID, BLUE, ORANGE = "#1f1f1e", "#6b6a64", "#e4e3de", "#2a78d6", "#eb6834"
plt.rcParams.update({"font.family": "sans-serif", "font.size": 7, "axes.linewidth": 0.6, "pdf.fonttype": 42,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.labelcolor": TEXT,
                     "xtick.color": TEXT, "ytick.color": TEXT})
df = pd.read_csv(oven_csv); df["t"] = pd.to_datetime(df.SensorDateTime.str[:19]); s = df.set_index("t").P_kW.sort_index()
ses = pd.read_csv(sessions_csv, parse_dates=["start", "end"])
fig, (a, b) = plt.subplots(1, 2, figsize=(3.5, 1.75), constrained_layout=True, gridspec_kw={"width_ratios": [1.15, 1]})
d = s["2017-11-08 08:00":"2017-11-08 17:30"]
a.plot(d.index, d.values, lw=0.25, color=BLUE)
a.set_ylabel("Power (kW)"); a.set_ylim(0, 8.6)
a.set_xticks(pd.date_range("2017-11-08 08:00", "2017-11-08 17:00", freq="3h"))
a.set_xticklabels(["8:00", "11:00", "14:00", "17:00"])
a.annotate("heat-up", xy=(pd.Timestamp("2017-11-08 08:38"), 7.6), xytext=(pd.Timestamp("2017-11-08 10:50"), 7.9),
           fontsize=6, color=TEXT, arrowprops=dict(arrowstyle="->", lw=0.5, color=MUTED))
a.annotate("holding", xy=(pd.Timestamp("2017-11-08 10:20"), 3.9), xytext=(pd.Timestamp("2017-11-08 11:15"), 4.8),
           fontsize=6, color=TEXT, arrowprops=dict(arrowstyle="->", lw=0.5, color=MUTED))
a.text(pd.Timestamp("2017-11-08 11:30"), 1.0, "off", fontsize=6, color=MUTED)
a.set_title("(a)", loc="left", fontsize=7, fontweight="bold")
tr, te = ses[ses.start < "2017-12-01"], ses[ses.start >= "2017-12-01"]
f = stats.linregress(tr.dur_h, tr.energy_kwh)
b.scatter(tr.dur_h, tr.energy_kwh, s=6, color=BLUE, label="Oct–Nov (fit)", lw=0)
b.scatter(te.dur_h, te.energy_kwh, s=9, color=ORANGE, marker="D", label="Dec (test)", lw=0)
x = np.linspace(0, ses.dur_h.max(), 50); b.plot(x, f.intercept + f.slope * x, color=TEXT, lw=0.8)
b.set_xlabel("Hours switched on"); b.set_ylabel("Energy (kWh)")
b.text(0.03, 0.97, f"{f.intercept:.2f} kWh\n+ {f.slope:.2f} kW × hours on", transform=b.transAxes, va="top",
       fontsize=5.8, color=TEXT)
leg = b.legend(frameon=True, fontsize=5.6, loc="upper left", bbox_to_anchor=(0.0, 0.81), handletextpad=0.1, handlelength=1.2, borderpad=0.3, fancybox=False,
               framealpha=1, facecolor="#f3f2ee", edgecolor=MUTED)
leg.get_frame().set_linewidth(0.5)
b.grid(color=GRID, lw=0.5); b.set_axisbelow(True)
b.set_title("(b)", loc="left", fontsize=7, fontweight="bold")
for ext in ("pdf", "png"):
    fig.savefig(f"{out}/fig3_hipe.{ext}", dpi=600 if ext == "png" else None)
print("ok", f.intercept, f.slope)
