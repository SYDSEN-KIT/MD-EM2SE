import sys, pandas as pd, numpy as np
sys.stdout.reconfigure(encoding="utf-8")
D = sys.argv[1]
def load(m):
    df = pd.read_csv(f"{D}/{m}.csv")
    df["t"] = pd.to_datetime(df.SensorDateTime.str[:19])
    return df.set_index("t").P_kW.sort_index()
s = load("SolderingOven")
dt = s.index.to_series().diff().dt.total_seconds()
print("sampling median s:", dt.median(), " gaps>60s:", (dt > 60).sum(), " max gap h:", round(dt.max()/3600, 1))
act = s[s > 0.05]
sid = (act.index.to_series().diff() > pd.Timedelta("30min")).cumsum()
rows = []
for k, g in act.groupby(sid):
    a, b = g.index[0], g.index[-1]
    seg = s[a:b]
    dur = (b - a).total_seconds() / 3600
    if dur < 0.25: continue
    mx = seg.max()
    low = seg.rolling("2min").max() < 0.5 * mx
    hu_end = low[low].index[0] if low.any() else b
    hu_min = (hu_end - a).total_seconds() / 60
    hold = seg[hu_end:]
    e = (seg * seg.index.to_series().diff().dt.total_seconds().fillna(5) / 3600).sum()
    rows.append(dict(start=a, end=b, dur_h=dur, max_kw=mx, heatup_min=hu_min,
                     heatup_kwh=(seg[:hu_end] * 5 / 3600).sum(), hold_kw=hold.mean(), energy_kwh=e))
S_ = pd.DataFrame(rows)
S_.to_csv(f"{D}/oven_sessions.csv", index=False)
print("sessions:", len(S_), " total energy kWh:", round(S_.energy_kwh.sum(), 1), " on-hours:", round(S_.dur_h.sum(), 1))
print(S_[["dur_h", "max_kw", "heatup_min", "heatup_kwh", "hold_kw"]].describe().round(2).to_string())
print("weekday sessions:", S_.start.dt.dayofweek.value_counts().sort_index().to_dict())
print("start hour dist:", S_.start.dt.hour.value_counts().sort_index().to_dict())
