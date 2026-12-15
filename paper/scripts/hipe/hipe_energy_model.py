import sys, pandas as pd, numpy as np
from scipy import stats
sys.stdout.reconfigure(encoding="utf-8")
D = sys.argv[1]
ses = pd.read_csv(f"{D}/oven_sessions.csv", parse_dates=["start", "end"]).sort_values("start").reset_index(drop=True)
ses["off_before_h"] = (ses.start - ses.end.shift()).dt.total_seconds() / 3600
# heat-up energy vs preceding off time
for lo, hi in [(0, 0.5), (0.5, 1), (1, 2), (2, 6), (6, 1e9)]:
    g = ses[(ses.off_before_h >= lo) & (ses.off_before_h < hi)]
    if len(g): print(f"off {lo}-{hi} h: n={len(g)}, heat-up {g.heatup_min.median():.1f} min, {g.heatup_kwh.median():.2f} kWh (mean {g.heatup_kwh.mean():.2f})")
# energy model E = a + b * duration ; fit Oct-Nov, test Dec
tr, te = ses[ses.start < "2017-12-01"], ses[ses.start >= "2017-12-01"]
fit = stats.linregress(tr.dur_h, tr.energy_kwh)
pred = fit.intercept + fit.slope * te.dur_h
err = (pred - te.energy_kwh)
print(f"\nfit on {len(tr)} Oct-Nov sessions: E = {fit.intercept:.2f} kWh + {fit.slope:.2f} kW x hours (R2 {fit.rvalue**2:.3f})")
print(f"test on {len(te)} Dec sessions: total measured {te.energy_kwh.sum():.1f} kWh, predicted {pred.sum():.1f} kWh "
      f"({100*(pred.sum()-te.energy_kwh.sum())/te.energy_kwh.sum():+.1f}%), per-session MAPE {100*np.mean(np.abs(err)/te.energy_kwh):.1f}%")
# break-even: keep hot vs switch off for a gap of g hours
P_hold = fit.slope; E_heat = ses[ses.off_before_h > 2].heatup_kwh.median()
print(f"\nhold power {P_hold:.2f} kW, cold heat-up spike {E_heat:.2f} kWh (median), "
      f"switch-on cost {fit.intercept:.2f} kWh (fit, used in the model)")
print(f"break-even idle gap (switch-on cost / hold power): {60*fit.intercept/P_hold:.0f} min")
# daily usage pattern
ses["date"] = ses.start.dt.date
day = ses.groupby("date").agg(sessions=("start", "size"), on_h=("dur_h", "sum"), kwh=("energy_kwh", "sum"))
print(f"\nproduction days {len(day)}; sessions/day {day.sessions.mean():.2f}; on-hours/day median {day.on_h.median():.1f}; kWh/day median {day.kwh.median():.1f}")
gaps = ses.off_before_h[(ses.start.dt.date == ses.end.shift().dt.date)]
print("same-day gaps between sessions (h):", gaps.describe().round(2).to_dict())
