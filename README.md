# MD-EM2SE – From Multidimensional Petri Net Models to Simulation Experiments

<img width="260" align="left" alt="SYDSEN logo" src="assets/research_group_logo.png" />

<br>

>    **Short summary**  
>    This repository implements MD-EM2SE (Multidimensional Executable Model-to-Simulation Experiment), the methodology of the paper *Model-Guided Simulation Experiment Generation for Energy-Aware Decision Support in Digital Twins*.  
>    MD-EM2SE extends [EM2SE](https://github.com/SYDSEN-KIT/EM2SE) to models that also track quantities such as energy or waste. It reads an MDPNML file of a multidimensional stochastic Petri net, suggests the KPIs the model offers (including energy per job and the time a job spends in the system), lets the decision maker define decision options, and then generates, runs and ranks the experiments in MDPySPN. A circuit-board soldering line based on the open HIPE smart-meter data serves as the case study.
<br><br>

---

## 1. Purpose and context

A simulation-based digital twin (DT) can test operational changes before they
are made on the real system. In manufacturing, many of these changes trade
energy against time, e.g. switching a machine off when it is idle saves
energy but can delay the next job. Comparing such options needs simulation
experiments: someone has to decide which KPIs matter, which options to
compare, how long to simulate, how many replications to run and how to rank
the results. Today this usually needs a simulation expert who knows the model.

Our earlier methodology EM2SE derives most of this from a stochastic Petri
net in PNML, but only for KPIs that follow from the places and transitions of
the net (throughput, downtime, buffer levels). MD-EM2SE starts from a
multidimensional model in MDPNML, where transitions and places can also
change quantities such as energy or waste (dimensions). It follows the chain

```
A_MD  →  M_MD + Γ_MD  →  I_req,MD  →  I  →  W_MD  →  Y_MD  →  D*
```

| Symbol | Meaning |
|---|---|
| *A*<sub>MD</sub> | machine-readable model description (an MDPNML file) |
| *M*<sub>MD</sub> | executable MDPySPN simulation model, built from *A*<sub>MD</sub> |
| Γ<sub>MD</sub> | human-readable model summary: candidate KPIs, including the new dimension KPIs, candidate decision variables, and the model settings that decision options can change |
| *I*<sub>req,MD</sub> | decision-input requirements: what the decision maker has to confirm or provide |
| *I* | completed decision-maker input: selected KPIs and weights, decision options, experiment settings |
| *W*<sub>MD</sub> | experiment tuples: one per combination of options, with horizon, replications and seeds |
| *Y*<sub>MD</sub> | KPI results per replication, including dimension totals, aggregated with confidence intervals |
| *D*\* | ranked set of candidate configurations |

<p align="center">
  <img width="760" alt="MD-EM2SE methodology" src="docs/md_em2se_methodology.png" />
  <br><em>The MD-EM2SE chain. The first and last stages are automated; the decision maker completes the input in between.</em>
</p>

What MD-EM2SE adds to EM2SE:

- **Dimension KPIs.** For every declared dimension the model summary proposes
  its total (e.g. total energy) and its value per finished unit (e.g. energy
  per job).
- **Time in the system.** The mean time a unit spends in the system is
  derived from the net structure alone, without using labels: the extractor
  finds the places that hold a unit and applies Little's law to them.
- **Decision options.** In EM2SE a decision variable is one model parameter,
  e.g. a capacity. In MD-EM2SE the decision maker defines named options, and
  each option can set several model settings at once, e.g. an oven
  switch-off rule or a soldering schedule. Every combination of options is
  one candidate.
- **Composite KPIs**, e.g. CO<sub>2</sub> per job from the Energy dimension
  and an emission factor entered by the decision maker.

The decision maker stays in the loop: suggestions are not decisions, and
nothing runs until the decision maker has selected the KPIs, weights, options
and settings. MD-EM2SE works in the analysis layer of the data-driven DT
framework of Friederich et al. (2022).

<p align="center">
  <img width="560" alt="DT framework of Friederich et al." src="docs/dt_framework.png" />
  <br><em>Simplified DT framework of Friederich et al. (2022) and Lazarova-Molnar (2024) (Fig. 1 of the paper). MD-EM2SE sits in the analysis component (blue).</em>
</p>

**The case study.** The paper shows MD-EM2SE on an MDPNML model of a
soldering line for circuit boards, with energy values from the HIPE data set
(section 7). It shows that the chain works end to end on one model; it is not
an evaluation across many models. The code itself is not tied to this model:
any MDPNML file that follows the supported profile (section 5.2) can be
uploaded.

---

## 2. How the code implements the methodology

| Step (paper) | Where in the code |
|---|---|
| *A*<sub>MD</sub>: check that the MDPNML file can be parsed and run | `mdpnml_profile_validator.py` |
| *A*<sub>MD</sub> → *M*<sub>MD</sub>: parse MDPNML with its dimensions and impacts, build the MDPySPN model | `parse_mdpnml_to_mdspn_and_metadata` in `mdpnml_to_decision_schema.py` |
| *M*<sub>MD</sub> → Γ<sub>MD</sub>: label rules, dimension KPIs, candidate decision variables | `infer_place_role`, `infer_transition_role`, `extract_model_interface` in `mdpnml_to_decision_schema.py` |
| Γ<sub>MD</sub>: KPIs from the net structure (per-unit KPIs, time in the system) | `compute_entity_weights`, `derive_structural_kpis` in `mdpnml_to_decision_schema.py` |
| Γ<sub>MD</sub>: model settings that decision options can change | `build_bindable_parameters` in `mdpnml_to_decision_schema.py` |
| Γ<sub>MD</sub> → *I*<sub>req,MD</sub> | `generate_decision_input_requirements` in `mdpnml_to_decision_schema.py` |
| *I*: decision maker completes the input | "Run Experiment" form in `app_mdpnml.py` (saved as `completed_decision_input.json`) |
| *I*: decision options from the table of model settings | `build_alternative_variables` in `decision_alternatives.py` |
| *I* → *W*<sub>MD</sub>: candidates (all combinations of options), common seeds | `generate_md_experiment_tuples.py` |
| *W*<sub>MD</sub> → *Y*<sub>MD</sub>: run MDPySPN, read the KPIs and dimension totals, mean / median / std / CI | `run_experiment_plan`, `extract_kpi_value`, `summarize_results` in `run_mdpyspn_experiment.py` |
| *Y*<sub>MD</sub> → *D*\*: min-max normalisation, weighted score, ranking | `rank_candidates` in `run_mdpyspn_experiment.py` |

All files are in `dt_experiment_generator_mdpnml/`. `run_pipeline` in
`mdpnml_to_decision_schema.py` runs the steps up to *I*<sub>req,MD</sub> and
writes their output as JSON; `execute_experiment_pipeline` in
`run_mdpyspn_experiment.py` runs the steps from *W*<sub>MD</sub> on.

---

## 3. Project structure

```text
MD-EM2SE/
├─ dt_experiment_generator_mdpnml/
│  ├─ app_mdpnml.py                     # Streamlit app: upload, validation, model summary, experiment form, results
│  ├─ mdpnml_to_decision_schema.py      # MDPNML parser, label and structure rules, model summary Γ_MD, requirements I_req,MD
│  ├─ mdpnml_profile_validator.py       # checks the MDPNML file against the supported profile
│  ├─ decision_alternatives.py          # decision options from the table of model settings
│  ├─ generate_md_experiment_tuples.py  # candidates and experiment tuples W_MD
│  ├─ run_mdpyspn_experiment.py         # runs W_MD in MDPySPN, KPIs, confidence intervals, ranking
│  ├─ mdpnml_writer.py                  # writes a model back to MDPNML (used by the tests)
│  └─ tests/                            # tests and the small models they use
├─ reproduce_paper.py                   # re-runs the main experiment of the paper and checks the numbers
├─ examples/
│  ├─ hipe_soldering_line.mdpnml        # the model of the case study
│  ├─ heatSeal_multi.mdpnml             # a small heat-sealing model with energy and material dimensions
│  ├─ decision_options.csv              # the decision options of the case study, as entered in the app
│  └─ quickstart.py                     # the whole chain from Python on a smaller experiment
├─ paper_results/                       # inputs and results of the main experiment (see paper_results/README.md)
├─ paper/                               # the whole case study: HIPE data, model, all experiments and figures (see paper/README.md)
├─ components/                          # bundled, modified copy of MDPySPN (see components/README.md)
├─ docs/                                # images used in this README
├─ assets/                              # logos shown in the app
└─ requirements.txt
```

Files written while running (`output/`, `streamlit_output/`, `runs/`,
`paper/results/`, `paper/figures/`) are ignored by git.

---

## 4. Installation & running the app

### 4.1. Prerequisites

- Python ≥ 3.10 (tested with 3.11.9 on Windows 11)
- `pip`

The process flow view is drawn in the browser, so the app needs no Graphviz
installation. Only the model figure of the paper
(`paper/scripts/figures/make_fig2_model_hipe.py`) needs the Graphviz system
package.

### 4.2. Installation

```bash
git clone https://github.com/SYDSEN-KIT/MD-EM2SE.git
cd MD-EM2SE

python -m venv .venv
source .venv/bin/activate        # Windows (Git Bash): source .venv/Scripts/activate
                                 # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4.3. Run the application

Start the app from the repository folder (it looks for `assets/` and
`components/` there):

```bash
streamlit run dt_experiment_generator_mdpnml/app_mdpnml.py
```

Then open http://localhost:8501 in your browser.

---

## 5. Usage

### 5.1. Walking through the app

Upload an MDPNML file (for example `examples/hipe_soldering_line.mdpnml`) and
click **Parse MDPNML and Generate Decision Input Requirements**. The app then
offers six views:

- **Validation**: whether the file fits the supported profile, with the
  number of places, transitions, arcs, stochastic parameters, candidate KPIs
  and candidate decision variables. Errors and warnings are listed below.
- **Process Flow View**: the Petri net drawn from the parsed file, to check
  that the model is the one you expect.
- **Model Summary**: the model summary Γ<sub>MD</sub>. Every candidate KPI is
  shown with its source element, how it is measured, the suggested direction
  and the rule that produced it; every candidate decision variable with its
  current value or distribution.
- **Decision Input Requirements**: *I*<sub>req,MD</sub> as JSON, also for
  download.
- **Run Experiment**: the form in which the decision maker completes the input
  (see below), and afterwards the results.
- **Raw Metadata**: everything the parser read from the file.

<p align="center">
  <img width="760" alt="Validation view" src="docs/app_validation.png" />
  <br><em>Validation view for the model of the case study: 28 places, 26 transitions, 70 arcs, 21 candidate KPIs and 18 candidate decision variables.</em>
</p>

<p align="center">
  <img width="760" alt="Process flow view" src="docs/app_process_flow.png" />
  <br><em>Process flow view generated from the MDPNML file (top of the net). Each transition has one stripe per dimension, as in MDPySPN.</em>
</p>

<p align="center">
  <img width="760" alt="Model summary view" src="docs/app_model_summary.png" />
  <br><em>Model summary Γ<sub>MD</sub>: each candidate KPI with its source, measurement, suggested direction and the reason for the suggestion.</em>
</p>

In **Run Experiment** the decision maker can first use **Run the model as it
is**: it simulates the model unchanged and shows all suggested KPIs, without
any choice of KPIs, weights or options. To compare options, the decision
maker:

1. **selects KPIs**, sets their direction and gives each a weight (the
   weights are rescaled to sum to 1). Under *Composite indicator* a KPI can
   combine dimensions with factors, e.g. CO<sub>2</sub> per job = 0.363 kg/kWh
   × Energy per job;
2. **defines decision options** in the table *Define decision alternatives*.
   Each row sets one model setting for one option, as in
   [`examples/decision_options.csv`](examples/decision_options.csv):

   | variable | option | parameter | value |
   |---|---|---|---|
   | Oven switch-off | Off after 15 min idle | delay: Switch off oven after idle time | 0.25 |
   | Soldering schedule | Two soldering windows (11:00, 15:30) | delay: Open first soldering window | 4.0 |
   | ... | | | |

   A value can be a number, a factor such as `x1.2` (stretches a time
   distribution by 1.2), or a distribution in JSON, such as
   `{"type": "expon", "a": 0, "b": 4.5, "c": 0}`. An option without rows
   leaves the model unchanged. Every combination of options becomes one
   candidate configuration. Single model parameters can also be varied
   directly under *Select Decision Variables*, as in EM2SE;
3. checks the **simulation settings**: horizon, replications and confidence
   level.

<p align="center">
  <img width="760" alt="Run experiment form" src="docs/app_run_experiment.png" />
  <br><em>Decision options of the case study entered in the table: three soldering schedules, each setting the delays of five calendar transitions, and three switch-off rules.</em>
</p>

**Generate W and Run MDPySPN Experiment** then builds the experiment tuples,
runs all replications and shows the ranking, the summary per candidate and the
result of every replication. All inputs and results can be downloaded (JSON
and CSV) and are also written to `streamlit_output/`.

<p align="center">
  <img width="760" alt="Ranked candidates" src="docs/app_results.png" />
  <br><em>Ranking of the nine options of the case study in the app (10 replications per option for this screenshot; the paper uses 200).</em>
</p>

### 5.2. Preparing your own MDPNML file

The parser accepts MDPNML files that describe an executable multidimensional
stochastic Petri net for MDPySPN:

- the declared dimensions, e.g.
  `<dimensions><dimension name="time"/><dimension name="Energy"/></dimensions>`;
- places with readable names and initial markings; a place in which waiting
  time should count for a dimension (e.g. an oven that is hot and idle) is
  marked with `dimensionTracked`;
- transitions with readable names, marked `type="T"` (timed) or `type="I"`
  (immediate), with a distribution for every timed transition, either nested
  (`<distribution><type>expon</type><parameters><a>0</a><b>4.5</b></parameters></distribution>`)
  or as attributes (`distribution="expon" a="0" b="4.5"`);
- the impact of a transition on a dimension, per firing (`delta`) or per hour
  (`rate`):
  `<impactedDimensions><impactedDimension name="Energy"><impactType>rate</impactType><impactValue>1.05</impactValue></impactedDimension></impactedDimensions>`;
- weights for competing immediate transitions where needed;
- arcs that are input, output or inhibitor arcs.

The label rules work as in EM2SE: names such as `p1` or `t3` give a correct
model summary but few useful suggestions. The dimension KPIs and the time in
the system do not depend on the labels, except that a place called e.g.
"Completed jobs" is chosen as the output place when several places collect
finished units. The rules are in `infer_place_role`, `infer_transition_role`
and `derive_structural_kpis` in `mdpnml_to_decision_schema.py`.

**Distribution parameters** are passed to `scipy.stats` in MDPySPN's order.
For an exponential distribution `a` is the location (normally 0) and `b` the
mean; for a triangular distribution `a` is the position of the mode between 0
and 1, `b` the minimum and `c` the width. The full table is in
[components/README.md](components/README.md).

### 5.3. Without the app

The steps can also be called from Python. `examples/quickstart.py` runs the
whole chain on the soldering line with 2 × 2 options and takes about a
minute:

```bash
python examples/quickstart.py          # optional: number of runs per option (default 5)
```

Tests:

```bash
python -m pytest -q dt_experiment_generator_mdpnml/tests
```

---

## 6. Reproducing the paper results

```bash
python reproduce_paper.py
```

The script parses `examples/hipe_soldering_line.mdpnml`, takes the
decision-maker input of the paper from
`paper_results/completed_decision_input.json`, generates the 9 × 200
experiment tuples, runs them and compares the ranking with
`paper_results/candidate_ranking.csv`. It takes about 25 minutes on a laptop
and ends with `Same ranking as the paper: True` when every number matches.
The output goes to `runs/paper_reproduction/`.
`python reproduce_paper.py --reps 3` is a quick test of the setup; it runs
fewer replications and skips the comparison.

The other parts of the case study (the HIPE energy model, the calibration of
the demand, the demand sweep behind Fig. 4, the changed assumptions and the
output checks) are produced by the scripts in `paper/`; see
[paper/README.md](paper/README.md). All runs together take about 4–5 hours
with 10 processes in parallel.

Replication *i* uses seed 1000 + *i* for every candidate, and each transition
has its own random stream (common random numbers, see
[components/README.md](components/README.md)). Identical numbers need the
bundled `components/` and the package versions in `requirements.txt`; much
newer or older NumPy/SciPy versions may give slightly different numbers.

---

## 7. The case study: when should the soldering oven run?

**Model** (`examples/hipe_soldering_line.mdpnml`). A soldering line for
circuit boards; time is in hours. The model declares three dimensions: time,
Energy (kWh) and Waste (scrapped jobs). It has 28 places, 26 transitions (16
timed, 10 immediate) and 70 arcs.

<p align="center">
  <img width="760" alt="Model of the soldering line" src="docs/fig2_model_hipe.png" />
  <br><em>The soldering line in MDPySPN notation (Fig. 2 of the paper). Each transition has one stripe per dimension; the daily calendar is left out.</em>
</p>

- Each job, a batch of boards, is printed with solder paste, fitted with
  components by a pick-and-place machine and soldered in an oven, then
  inspected. 94% of the jobs pass, 5% are reworked by hand and inspected
  again, 1% are scrapped. Jobs arrive during a nine-hour working day
  (07:00–16:00), two per day on average.
- The oven is heated up when boards are waiting for it. It stays hot and keeps
  using energy until it is switched off.
- The energy values come from three months of smart-meter readings in the
  HIPE data set: each switch-on costs 1.11 kWh and the hot oven draws
  1.05 kW. Fitted on October and November, this predicts the total December
  energy within 0.1%. The screen printer and the pick-and-place machine draw
  0.54 kW together during the working day.
- HIPE contains no job data, so the job flow, the processing times and the
  inspection outcomes are assumptions. The demand of 2 jobs per day is
  calibrated so that the model reproduces the measured oven use per day.

<p align="center">
  <img width="560" alt="HIPE oven power and energy model" src="docs/fig3_hipe.png" />
  <br><em>(a) Power of the soldering oven on one day in HIPE; (b) energy per oven session, fitted on October and November and tested on December (Fig. 3 of the paper).</em>
</p>

**Decision problem.** When should the oven be heated and when should it be
switched off? Switching off saves energy, but the next job has to wait for the
heat-up.

**Decision-maker input** (chosen from 21 candidate KPIs and the 38 model
settings that options can change):

| KPI | Direction | Weight |
|---|---|---|
| `CO2_per_job` (Energy per completed job × 0.363 kg CO<sub>2</sub>/kWh) | minimise | 0.5 |
| `Lead_time` (mean time a job spends in the line) | minimise | 0.5 |

Energy per job, total energy, completed jobs, waste per job and the number of
oven heat-ups are reported with weight 0.

Decision options: **soldering schedule** ∈ {heat on demand (07:00–18:00), two
soldering windows (11:00, 15:30), one soldering window (15:00)} and **oven
switch-off** ∈ {at the end of the window, after 1 h idle, after 15 min idle},
so 3 × 3 = 9 candidates. Horizon 672 h (four weeks), 200 replications, 95%
confidence level: 1,800 simulation runs.

**Result** (Table III of the paper):

| Rank | Soldering schedule | Oven switch-off | CO<sub>2</sub> per job in kg (mean ± 95% CI) | Time in the line in h (mean ± 95% CI) | Weighted score |
|---|---|---|---|---|---|
| 1 | Heat on demand (07:00-18:00) | Off after 15 min idle | 1.733 ± 0.020 | 6.49 ± 0.11 | 0.839 |
| 2 | Heat on demand (07:00-18:00) | Off after 1 h idle | 1.904 ± 0.021 | 6.47 ± 0.11 | 0.734 |
| 3 | Two soldering windows (11:00, 15:30) | Off after 15 min idle | 1.608 ± 0.022 | 7.74 ± 0.13 | 0.704 |
| 4 | Two soldering windows (11:00, 15:30) | Off after 1 h idle | 1.666 ± 0.024 | 7.72 ± 0.13 | 0.669 |
| 5 | Two soldering windows (11:00, 15:30) | Off at end of window | 1.687 ± 0.025 | 7.72 ± 0.13 | 0.657 |
| 6 | Heat on demand (07:00-18:00) | Off at end of window | 2.293 ± 0.032 | 6.41 ± 0.11 | 0.500 |
| 7 | One soldering window (15:00) | Off after 15 min idle | 1.500 ± 0.023 | 9.32 ± 0.15 | 0.500 |
| 8 | One soldering window (15:00) | Off after 1 h idle | 1.564 ± 0.026 | 9.31 ± 0.15 | 0.462 |
| 9 | One soldering window (15:00) | Off at end of window | 1.608 ± 0.028 | 9.31 ± 0.15 | 0.434 |

The ranking table in the app shows the weighted score, every KPI mean with its
confidence interval, and the normalised KPI values behind the score.

Because no option is best on both KPIs, the ranking depends on the weights and
on the demand. Fig. 4 re-ranks the options for every weighting at 14 demand
levels between 1 and 7.5 jobs per day, without new runs.

<p align="center">
  <img width="480" alt="Option ranked first for each demand and weighting" src="docs/fig4_decision_map_hipe.png" />
  <br><em>Option ranked first for each demand level and each weighting of the two KPIs (Fig. 4 of the paper).</em>
</p>

---

## 8. Current limitations

- Dimensions can only change per transition firing or per hour spent in a
  place, and only by fixed numbers.
- The time in the system and the per-unit KPIs need a place that collects
  finished units; for nets without one they are not proposed.
- Defining an option means mapping a real choice to model settings, e.g. a
  soldering schedule to the delays of the calendar transitions, which needs
  some familiarity with the model.
- The candidates are all combinations of options, which grows quickly with the
  number of decision variables. Replications run one after another.
- The warm-up period is stored with the experiment but not removed from the
  KPIs. Constraints are part of the input structure but are not evaluated.
- The weighted score scales each KPI between the best and the worst
  candidate. Scores therefore change when candidates are added or removed.

---

## 9. Troubleshooting

- *Port 8501 already in use*: `streamlit run dt_experiment_generator_mdpnml/app_mdpnml.py --server.port 8502`
- *Logos are missing in the app header*: start the app from the repository
  folder, not from `dt_experiment_generator_mdpnml/`.
- *"Unknown parameter ... in option ..."*: the `parameter` column of the
  decision options must name a model setting exactly as the app lists it
  (e.g. `delay: Switch off oven after idle time`).
- *All replications of a candidate give the same value*: check the
  distribution parameters. An exponential written with the mean in `a` and
  `b = 0` has no randomness (see section 5.2).

---

## 10. Data

The case study uses the HIPE data set (S. Bischof, H. Trittenbach, M. Vollmer,
D. Werle, T. Blank, and K. Böhm, "HIPE: An energy-status-data set from
industrial production," ACM e-Energy 2018, pp. 599–603), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The repository
contains only values we derived from it (`paper/data/hipe/`);
`paper/scripts/hipe/prepare_hipe.py` derives them again from the original
download.

---

## 11. Citations

The code belongs to the paper "Model-Guided Simulation Experiment Generation
for Energy-Aware Decision Support in Digital Twins" by Ohad Daniel and Prof.
Sanja Lazarova-Molnar, which is currently under review. We will add the
reference once it is published.

MD-EM2SE extends EM2SE:

> O. Daniel and S. Lazarova-Molnar, "From Petri Net Models to Executable Simulation Experiments: A Model-Guided Methodology for Automated Experiment Design in Simulation-Based Digital Twins," 12th Federation of European Simulation Societies Conference (EUROSIM 2026), *Procedia Computer Science*, 2026. ([ResearchGate](https://www.researchgate.net/publication/413676908_From_Petri_Net_Models_to_Executable_Simulation_Experiments_A_Model-Guided_Methodology_for_Automated_Experiment_Design_in_Simulation-Based_Digital_Twins), code: https://github.com/SYDSEN-KIT/EM2SE)

which builds on:

> O. Daniel and S. Lazarova-Molnar, "From Decision-Maker Requirements to Executable Simulation Experiments for Digital Twin Decision Support," accepted for presentation at the Winter Simulation Conference (WSC), 2026. ([ResearchGate](https://www.researchgate.net/publication/413676900_From_Decision-Maker_Requirements_to_Executable_Simulation_Experiments_for_Digital_Twin_Decision_Support), code: https://github.com/SYDSEN-KIT/DT-Decision-Support-Experiments)

and on the DT framework of:

> J. Friederich, D. P. Francis, S. Lazarova-Molnar, and N. Mohamed, "A framework for data-driven digital twins of smart manufacturing systems," *Computers in Industry*, vol. 136, 103586, 2022.

> S. Lazarova-Molnar, "A Vision for Advancing Digital Twins Intelligence: Key Insights and Lessons from Decades of Research and Experience with Simulation," in *Proceedings of the 14th International Conference on Simulation and Modeling Methodologies, Technologies and Applications (SIMULTECH)*, pp. 5–10, 2024.

The simulation engine is MDPySPN (https://github.com/SYDSEN-KIT/MDPySPN) by
A. Khodadadi and S. Lazarova-Molnar.

---

## 12. License

The code is licensed under the GNU General Public License v3.0 (see
`LICENSE`), the same license as MDPySPN, which is bundled in `components/`.

Not covered by this license:

- the KIT and SYDSEN logos in `assets/`;
- the figures from the paper in `docs/`;
- the values in `paper/data/hipe/`, which are derived from the HIPE data set
  and keep its license, CC BY 4.0.
