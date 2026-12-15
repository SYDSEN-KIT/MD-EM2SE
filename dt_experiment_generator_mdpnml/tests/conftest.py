"""Test setup: import the prototype modules and run every test from a scratch folder (tests/_output/),
so that the event logs, CSV fixtures, and MDPNML files the tests write do not land in the repository."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
WORK = HERE / "_output"
WORK.mkdir(exist_ok=True)
os.chdir(WORK)
