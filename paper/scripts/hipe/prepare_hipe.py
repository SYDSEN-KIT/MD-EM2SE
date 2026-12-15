"""Rebuild the derived HIPE data in paper/data/hipe/ and the HIPE figure from the raw HIPE download.

HIPE (Bischof et al., ACM e-Energy 2018), CC BY 4.0: https://www.energystatusdata.kit.edu/hipe.php
Download the cleaned three-month file "hipe_cleaned_v1.0.1_geq_2017-10-01_lt_2018-01-01.zip" and run, from the
repository root:

    python paper/scripts/hipe/prepare_hipe.py <path/to/hipe_cleaned_...zip>

Steps (each script can also be run on its own):
  1. hipe_extract.py        SolderingOven, ScreenPrinter, PickAndPlaceUnit -> paper/data/hipe/raw/<machine>.csv
  2. hipe_sessions.py       heating sessions of the oven -> oven_sessions.csv
  3. hipe_crossval.py       month-wise cross-validation of E = a + b * hours_on -> hipe_crossval.json
  4. hipe_energy_model.py   holding power, heat-up energy, break-even idle time -> energy_model_output.txt
  5. hipe_daily_pattern.py  working day and base load of the line machines -> daily_pattern.json
  6. make_fig3_hipe.py      oven power on one day, held-out month -> paper/figures/fig3_hipe.{png,pdf}
The raw CSVs (about 100 MB) are not committed; paper/data/hipe/raw/ is ignored by git.
"""
import os
import shutil
import subprocess
import sys

zip_path = os.path.abspath(sys.argv[1])
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "paper", "data", "hipe")
RAW = os.path.join(DATA, "raw")
os.makedirs(RAW, exist_ok=True)


def run(script, *args, stdout=None):
    cmd = [sys.executable, os.path.join(HERE, script), *args]
    print(">", os.path.basename(script), *[os.path.relpath(a, ROOT) if os.path.isabs(a) else a for a in args], flush=True)
    subprocess.run(cmd, check=True, stdout=stdout)


for machine in ("SolderingOven", "ScreenPrinter", "PickAndPlaceUnit"):
    run("hipe_extract.py", zip_path, machine, RAW)
run("hipe_sessions.py", RAW)
shutil.copy(os.path.join(RAW, "oven_sessions.csv"), os.path.join(DATA, "oven_sessions.csv"))
run("hipe_crossval.py", os.path.join(DATA, "oven_sessions.csv"), os.path.join(DATA, "hipe_crossval.json"))
with open(os.path.join(DATA, "energy_model_output.txt"), "w", encoding="utf-8") as f:
    run("hipe_energy_model.py", DATA, stdout=f)
run("hipe_daily_pattern.py", RAW, os.path.join(DATA, "oven_sessions.csv"), os.path.join(DATA, "daily_pattern.json"))
run(os.path.join("..", "figures", "make_fig3_hipe.py"), os.path.join(RAW, "SolderingOven.csv"),
    os.path.join(DATA, "oven_sessions.csv"), os.path.join(ROOT, "paper", "figures"))
print("done")
