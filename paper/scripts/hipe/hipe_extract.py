import sys, zipfile, pandas as pd
zp, machine, out = sys.argv[1], sys.argv[2], sys.argv[3]
z = zipfile.ZipFile(zp)
name = [n for n in z.namelist() if n.split("/")[-1].startswith(machine + "_")][0]
cols = ["SensorDateTime", "P_kW"]
parts = []
with z.open(name) as f:
    for chunk in pd.read_csv(f, usecols=cols, chunksize=200000):
        parts.append(chunk)
df = pd.concat(parts)
df.to_csv(f"{out}/{machine}.csv", index=False)
print(machine, len(df), df.SensorDateTime.iloc[0], df.SensorDateTime.iloc[-1], flush=True)
