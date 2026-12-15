# components/ — bundled copy of MDPySPN

This folder is a copy of the `components/` package of MDPySPN
(https://github.com/SYDSEN-KIT/MDPySPN), the multidimensional stochastic Petri
net library that runs the simulations. It is based on upstream commit
`999772e` (3 June 2026) with the changes listed below. It is included so that
the repository runs without installing MDPySPN separately and so that the
results do not change when MDPySPN changes.

MDPySPN is licensed under the GNU General Public License v3.0, and so is this
repository (see `../LICENSE`).

## What we changed

- `spn_simulate.py`: optional common random numbers. `set_crn_seed(seed)`
  gives each timed transition, and each group of competing immediate
  transitions, its own random stream. All candidates of an experiment then get
  the same job arrivals, processing times and inspection outcomes, so the
  differences between them come from the decision options alone. Without
  `set_crn_seed`, all delays come from one global stream, as in upstream
  MDPySPN.
- `spn_simulate.py`: the place statistics (`total_tokens`, `time_non_empty`)
  are updated before every firing. Upstream, tokens moved by a firing bypass
  `add_tokens`/`sub_tokens`, so these statistics only saw the final marking.
  MD-EM2SE needs them for the time-in-state and average-marking KPIs and for
  the time in the system.
- `RNGFactory.py`: `get_delay` takes an optional `random_state`, the stream
  used by the common random numbers.
- `spn_visualization.py`: `build_spn_digraph` returns the Graphviz graph
  without drawing it; the web app shows it in the browser. `draw_spn` works as
  before.

`spn.py`, `spn_io.py` and `Dynamic_Guard.py` are unchanged.

## Distribution parameters

`RNGFactory.get_delay` passes the parameters `a`, `b`, `c` of a transition
straight to `scipy.stats`:

| MDPNML type | call | meaning |
|---|---|---|
| `expon`   | `expon.rvs(a, b)`      | `a` = location (normally 0), `b` = mean |
| `triang`  | `triang.rvs(a, b, c)`  | `a` = position of the mode between 0 and 1, `b` = minimum, `c` = width (maximum = `b + c`) |
| `uniform` | `uniform.rvs(a, b)`    | `a` = minimum, `b` = width |
| `norm`    | `norm.rvs(a, b)`       | `a` = mean, `b` = standard deviation |
| `det`     | —                      | fixed delay `a` |

An exponential written as `a="48"`, `b="0"` therefore gives a fixed delay of
48, not a random one with mean 48.
