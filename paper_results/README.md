# paper_results/ — the main experiment of the paper

These files belong to the main experiment of the case study (Section IV of
the paper): the model `examples/hipe_soldering_line.mdpnml`, 2 weighted KPIs
(CO<sub>2</sub> per job and time in the line) plus 5 reported KPIs, 2
decision variables with 3 options each, 9 candidate configurations × 200
replications, horizon 672 h, 95% confidence level. `candidate_ranking.csv`
contains the numbers of Table III.

The files were written by this code on 15 December 2026 with
`python paper/scripts/experiments/experiments_hipe_line.py . main 2 200`.

| File | Step of the methodology | Content |
|---|---|---|
| `mdpnml_profile_validation.json` | check of *A*<sub>MD</sub> | result of the MDPNML profile check (28 places, 26 transitions, 70 arcs) |
| `model_metadata.json` | *A*<sub>MD</sub> → *M*<sub>MD</sub> | places, transitions, arcs, markings, distributions, dimensions and impacts read from the MDPNML file |
| `model_interface.json` | *M*<sub>MD</sub> → Γ<sub>MD</sub> | the model summary: candidate KPIs, decision variables, adjustable model settings |
| `decision_input_requirements.json` | Γ<sub>MD</sub> → *I*<sub>req,MD</sub> | what the decision maker has to confirm or provide |
| `option_settings.json` | *I* | the decision options as rows {variable, option, parameter, value}, as in the table of the app |
| `completed_decision_input.json` | *I* | the input chosen in the paper: KPIs with weights and directions, decision options, experiment settings |
| `experiment_tuple_set_W.json` | *W*<sub>MD</sub> | one experiment tuple per candidate, with the seeds of all replications |
| `replication_results.csv` | *Y*<sub>MD</sub> | KPI values of every replication |
| `candidate_summary.csv` | *Y*<sub>MD</sub> | mean, median, standard deviation and 95% CI half-width per candidate and KPI |
| `candidate_ranking.csv` | *D*\* | normalised KPIs, weighted score and rank |

`python reproduce_paper.py` runs the experiment again from
`completed_decision_input.json` and compares the result with
`candidate_ranking.csv`.
