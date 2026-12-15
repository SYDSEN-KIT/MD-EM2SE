# Soldering-line case study

This folder holds the input data and the scripts of the case study in the paper. Run all commands from the
repository root. Each script explains how to call it at the top of the file. The results and figures are not stored
in the repository; the scripts write them to `paper/results/` and `paper/figures/`. The inputs and results of
the main comparison are also stored in [`../paper_results/`](../paper_results/README.md).

```
paper/
  data/hipe/            values derived from the HIPE data set (the raw download is not included, see below)
  scripts/hipe/         reading and analysing the HIPE data
  scripts/model/        builds the MDPNML model
  scripts/experiments/  runs, analysis, checks, calibration (run_list.txt lists every run)
  scripts/figures/      figures of the paper
```

## Which script produces what

| Part of the case study | Input | Script |
|---|---|---|
| Model of the soldering line (Fig. 2 and size) | `examples/hipe_soldering_line.mdpnml` | `scripts/figures/make_fig2_model_hipe.py`, `scripts/model/build_hipe_line.py` |
| Oven power when hot, heat-up energy, idle time after which switching off saves energy | `data/hipe/oven_sessions.csv` | `scripts/hipe/hipe_energy_model.py` -> `data/hipe/energy_model_output.txt` |
| Check of the oven energy model, one month left out at a time | `data/hipe/oven_sessions.csv` | `scripts/hipe/hipe_crossval.py` -> `data/hipe/hipe_crossval.json` |
| Oven power on one day and in the left-out month (Fig. 3) | raw HIPE + `data/hipe/oven_sessions.csv` | `scripts/figures/make_fig3_hipe.py` |
| Model values from HIPE: base load, working hours, oven use per day | raw HIPE | `scripts/hipe/hipe_daily_pattern.py` -> `data/hipe/daily_pattern.json` |
| Demand and switch-off time of the current practice, fitted to HIPE | runs in `results/calibration/` | `scripts/experiments/calibration_table.py` -> `results/analysis/calibration.csv` |
| Main comparison of the 9 options (table, change compared with the current practice, how often each option comes first) | runs in `results/main_n200/` | `scripts/experiments/analyze_hipe_line.py` |
| Oven sessions in the model compared with HIPE (not used for fitting) | `results/main_n200/` + `data/hipe/oven_sessions.csv` | `scripts/experiments/hipe_line_sessions.py` |
| Results at different demand levels (Fig. 4) | runs in `results/sweep_demand_*/` | `scripts/experiments/analyze_hipe_line.py`, `scripts/figures/make_fig4_hipe.py` |
| Other assumptions changed: oven power, warm restart, soldering time, idle time, run length | runs in `results/hold_*`, `warm_2`, `solder_x*`, `sweep_timeout_2`, `horizon_2688h_2` | `scripts/experiments/analyze_hipe_line.py` (`analysis/report.md`) |
| Output checks: energy adds up, time in line matches the event log | `results/main_n200/` | `scripts/experiments/validate_hipe_line.py` |

Every experiment folder in `results/` keeps the output of each MD-EM2SE step:

- model summary: `model_interface.json`, `model_metadata.json`
- inputs the tool asks for: `decision_input_requirements.json`
- inputs as filled in: `completed_decision_input.json`
- decision options: `option_settings.json`
- list of experiments: `experiment_tuple_set_W.json`
- every single run: `replication_results.csv`
- results per option and ranking: `candidate_summary.csv`, `candidate_ranking.csv`

## Running it again

```bash
# model (already in the repository)
python paper/scripts/model/build_hipe_line.py examples/hipe_soldering_line.mdpnml

# experiments (written to paper/results/; paper/scripts/experiments/run_list.txt lists all of them)
python paper/scripts/experiments/experiments_hipe_line.py . main 2 200          # main comparison
python paper/scripts/experiments/experiments_hipe_line.py . demand 3.5 100      # one demand level
python paper/scripts/experiments/experiments_hipe_line.py . hold 0.66 2 100     # one changed assumption

# calibration runs
for j in 1 1.5 2 2.5 3 4 5; do
    MDEM2SE_RESULTS=paper/results/calibration python paper/scripts/experiments/experiments_hipe_line.py . timeout $j 20
done

# analysis, checks, figures
python paper/scripts/experiments/analyze_hipe_line.py .
python paper/scripts/experiments/validate_hipe_line.py . 100
python paper/scripts/experiments/hipe_line_sessions.py . 100
python paper/scripts/experiments/calibration_table.py
python paper/scripts/figures/make_fig4_hipe.py paper/results paper/figures
python paper/scripts/figures/make_fig2_model_hipe.py . paper/figures
```

One run takes about 1 second. The main comparison (1,800 runs) takes about 25 minutes on one core, and all runs
together take 4-5 hours with 10 processes in parallel. The runs use fixed random seeds (1000, 1001, ...), so you
get the same numbers on any machine with the package versions in `requirements.txt`.

## HIPE data

HIPE (S. Bischof, H. Trittenbach, M. Vollmer, D. Werle, T. Blank, and K. Böhm, "HIPE: An energy-status-data set
from industrial production," ACM e-Energy 2018, pp. 599-603) is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). To build the derived
values again, download the cleaned three-month file `hipe_cleaned_v1.0.1_geq_2017-10-01_lt_2018-01-01.zip` from
<https://www.energystatusdata.kit.edu/hipe.php> and run

```bash
python paper/scripts/hipe/prepare_hipe.py path/to/hipe_cleaned_v1.0.1_geq_2017-10-01_lt_2018-01-01.zip
```

This takes the soldering oven, screen printer, and pick-and-place machine out of the download, saves them in
`paper/data/hipe/raw/` (not in the repository), and builds `oven_sessions.csv`, `hipe_crossval.json`,
`energy_model_output.txt`, `daily_pattern.json`, and the HIPE figure again. HIPE has no job or order data, so job
arrivals, processing times, and inspection results in the model are assumptions.
