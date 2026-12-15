"""Month-fold cross-validation of the oven energy model E = a + b * hours_on, with bootstrap intervals."""
import sys, json
import numpy as np, pandas as pd
from scipy import stats
ses = pd.read_csv(sys.argv[1], parse_dates=["start", "end"]); out = sys.argv[2]
ses["month"] = ses.start.dt.month
rng = np.random.default_rng(0); res = {}
for m in [10, 11, 12]:
    tr, te = ses[ses.month != m], ses[ses.month == m]
    f = stats.linregress(tr.dur_h, tr.energy_kwh)
    pred = f.intercept + f.slope * te.dur_h
    tot = 100 * (pred.sum() - te.energy_kwh.sum()) / te.energy_kwh.sum()
    mape = 100 * np.mean(np.abs(pred - te.energy_kwh) / te.energy_kwh)
    boots = []
    for _ in range(2000):   # resample sessions of both the training and the test month
        a = tr.sample(len(tr), replace=True, random_state=rng.integers(1e9)); b = te.sample(len(te), replace=True, random_state=rng.integers(1e9))
        fb = stats.linregress(a.dur_h, a.energy_kwh); pb = fb.intercept + fb.slope * b.dur_h
        boots.append(100 * (pb.sum() - b.energy_kwh.sum()) / b.energy_kwh.sum())
    lo, hi = np.percentile(boots, [2.5, 97.5])
    res[m] = dict(n_test=len(te), heat_kwh=round(f.intercept, 3), hold_kw=round(f.slope, 3), total_err_pct=round(tot, 2),
                  total_err_ci=[round(lo, 1), round(hi, 1)], session_mape_pct=round(mape, 1), r2_train=round(f.rvalue**2, 3))
    print(m, res[m])
f = stats.linregress(ses.dur_h, ses.energy_kwh)
bs = [stats.linregress(*ses.sample(len(ses), replace=True, random_state=rng.integers(1e9))[["dur_h", "energy_kwh"]].T.values) for _ in range(2000)]
res["all"] = dict(heat_kwh=round(f.intercept, 3), hold_kw=round(f.slope, 3),
                  heat_ci=[round(np.percentile([b.intercept for b in bs], q), 2) for q in (2.5, 97.5)],
                  hold_ci=[round(np.percentile([b.slope for b in bs], q), 3) for q in (2.5, 97.5)], r2=round(f.rvalue**2, 3))
print("all", res["all"])
json.dump(res, open(out, "w"), indent=1)
