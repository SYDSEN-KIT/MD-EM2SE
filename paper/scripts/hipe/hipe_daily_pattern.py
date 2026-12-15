"""Daily operating pattern of the HIPE soldering line machines.

Per machine: production days, hours switched on per production day, mean power while on, typical first and last
hour switched on. For the soldering oven additionally: hours on and heating sessions per production day from the
session table (oven_sessions.csv), which are the calibration targets of the model.

usage: python hipe_daily_pattern.py <hipe_csv_dir> <oven_sessions.csv> <out.json>
"""
import json
import sys

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
D, sessions_csv, out = sys.argv[1], sys.argv[2], sys.argv[3]


def load(m):
    df = pd.read_csv(f"{D}/{m}.csv")
    df["t"] = pd.to_datetime(df.SensorDateTime.str[:19])
    return df.set_index("t").P_kW.sort_index()


res = {}
for m, thr in [("ScreenPrinter", 0.1), ("PickAndPlaceUnit", 0.05), ("SolderingOven", 0.1)]:
    s = load(m).resample("1min").mean().dropna()
    on = s > thr
    hours = on.groupby(s.index.date).sum() / 60
    prod = hours[hours > 0.25]                         # production day: switched on for more than 15 minutes
    first = [s[on & (s.index.date == d)].index.min().hour for d in prod.index]
    last = [s[on & (s.index.date == d)].index.max().hour for d in prod.index]
    res[m] = {"production_days": int(len(prod)),
              "hours_on_per_production_day_median": round(float(prod.median()), 2),
              "mean_kW_while_on": round(float(s[on].mean()), 3),
              "median_kW_while_on": round(float(s[on].median()), 3),
              "first_on_hour_median": float(np.median(first)), "last_on_hour_median": float(np.median(last))}
    print(m, res[m])

ses = pd.read_csv(sessions_csv, parse_dates=["start", "end"])
days = ses.start.dt.date.nunique()
res["SolderingOven_sessions"] = {"sessions": int(len(ses)), "production_days": int(days),
                                 "hours_on_per_production_day": round(float(ses.dur_h.sum() / days), 2),
                                 "sessions_per_production_day": round(float(len(ses) / days), 2),
                                 "holding_kW_median": round(float(ses.hold_kw.median()), 3),
                                 "heatup_min_median": round(float(ses.heatup_min.median()), 1),
                                 "heatup_kWh_median": round(float(ses.heatup_kwh.median()), 2)}
print("oven sessions", res["SolderingOven_sessions"])
json.dump(res, open(out, "w"), indent=1)
