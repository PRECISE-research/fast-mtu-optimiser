# MTU Discrete-Variable Linear Surrogates -- Python

Generates fast linear-regression surrogates for per-subject OpenSim muscle
parameter tuning, and applies them to new scaled models:

1. **Muscle parameter optimization** -- sets `OptimalFiberLength`/
   `TendonSlackLength` on a scaled model so muscles operate on a sensible
   region of the force-length curve, using a fitted linear (or, where
   justified, quadratic) surrogate instead of an iterative per-subject
   optimization.
2. **Handsfield strength scaling** -- sets `MaxIsometricForce` from subject
   height/mass via Handsfield et al. (2014) muscle-volume regression, a
   fast closed-form calculation applied directly.

The workflow: randomly scale many copies of a generic OpenSim model, run
the optimizer on each to build a training set, fit a linear surrogate of
each muscle's optimized parameters against the body scale factors, then
apply that fit **instantly** to any new scaled model.

## Installation

```bash
conda env create -f python/environment.yml
conda activate mtu-surrogates-opensim
python -c "import opensim; print(opensim.__version__)"   # sanity check
```

This creates a conda environment named `mtu-surrogates-opensim` with
Python 3.12, OpenSim 4.5.2, and the rest of this package's dependencies
(NumPy, pandas, SciPy, statsmodels, matplotlib, openpyxl).

### A note on OpenSim's dependencies

OpenSim's Python bindings are compiled against a specific NumPy ABI (the
`opensim` package's build string, e.g. `py312np20`, means "Python 3.12,
built against the NumPy 2.0 ABI"). If your environment's NumPy version
drifts from what the installed `opensim` build expects -- which happens
easily if you `pip install numpy` afterwards, or let a dependency solver
silently upgrade it -- `import opensim` either fails outright or crashes/
misbehaves at runtime in ways that are hard to trace back to the cause.
`environment.yml` pins a version/channel combination
(`opensim=4.5.2` from the `opensim-org` channel, `numpy=2.0.*`) that is
known to resolve and run correctly, so installing from it directly avoids
this class of problem.

If `conda env create` ever fails to solve, or a newer `opensim` release
breaks this:
1. Create an environment with *only* `python` and `opensim` pinned first
   (`conda create -n test-opensim python=3.12 opensim=4.5.2 -c opensim-org
   -c conda-forge`), confirm `import opensim` works, then add the rest of
   this package's dependencies on top -- narrows down whether `opensim`
   itself or a later package is the problem.
2. Check what NumPy version the `opensim` build string implies (the
   `pyXXXnpYY` suffix in `conda list`'s Build column) and pin NumPy to
   match, not the other way around.

## Repo layout

```
python/
  environment.yml           conda environment spec
  config/                    per-model config -- config_rajagopal2023.py, config_gait2392.py.
                             The ONLY files that should differ between models.
  opensim_utils/             joint-topology helpers (which joints a muscle spans,
                             independent-coordinate resolution for constrained coordinates)
  scaling/                   Latin Hypercube sample generation + manual anisotropic/
                             isotropic model scaling (scale_model_manual.py)
  optimizer/                 vectorized, cached, grouped muscle-parameter optimizer
  extraction/                per-sample muscle parameter extraction
  fitting/                   linear surrogate fitting (AIC-based linear/quadratic
                             model selection per muscle, statsmodels OLS) + diagnostic plots
  strength/                  Handsfield strength scaling
  deployment/                apply an already-fitted surrogate to a new scaled model
                             (optimised_model_mtu.py, incl. ROM diagnostic plots),
                             scale-factor recovery, minimalDeployment package builder
  determine_samples_to_process.py, run_training_pipeline.py, run_fitting.py, main.py
                             orchestration -- LHS sample -> scale -> optimize -> extract -> fit
```

## Quick start: run the pipeline for an existing model (Rajagopal2023)

```python
from config.config_rajagopal2023 import config_rajagopal2023
from run_training_pipeline import run_training_pipeline
from run_fitting import run_fitting

cfg = config_rajagopal2023()
run_training_pipeline(cfg)   # -> Results/Rajagopal2023/discreteVariables/sample_<id>.csv (resumable)
run_fitting(cfg)             # -> Results/Rajagopal2023/LinearModels/MTU_muscle_coefficients.csv + diagnostics
```

Or just run `python main.py` from inside `python/`.

### `run_training_pipeline` resume behavior

```python
run_training_pipeline(cfg, mode="resume")   # default
run_training_pipeline(cfg, mode="recreate")
```
- `mode="resume"` only (re)generates samples whose
  `discreteVariables/sample_<id>.csv` is missing, or whose recorded scale
  factors don't match what the current `cfg` would produce for that
  SampleID (flags + regenerates those -- e.g. after changing `cfg.N`,
  `cfg.ranges`, `cfg.model_size_range`, or `cfg.rng_seed`). If everything
  already matches, it returns immediately without building the reference
  cache or starting a worker pool.
- `mode="recreate"` ignores what's on disk and regenerates every sample.

**Parallelization**: samples are processed across a
`concurrent.futures.ProcessPoolExecutor` pool -- each worker is a separate
OS process with its own `opensim` import and model loads, so peak memory
scales roughly with worker count. Set `cfg.max_workers` to cap the pool
size if you hit memory pressure; `None` uses the executor's own default
(`os.cpu_count()`).

**Performance note**: `build_reference_cache` (a one-time cost for the
whole run) and `optim_muscle_params_cached` (once per sample) call the
OpenSim API in tight per-grid-point loops, and each call has real
marshaling overhead -- for Rajagopal2023's 36-muscle setup, expect these
to each take on the order of minutes per call on typical hardware. A full
`cfg.N=100` training run therefore benefits proportionally from
`cfg.max_workers` parallelism; lowering `cfg.N_eval` (the grid resolution)
also reduces per-call cost if needed.

### Applying a fitted model to a new subject

```python
from deployment.optimised_model_mtu import optimised_model_mtu

optimised_model_mtu("scaled_test.osim", "Raja", height=1.75, mass=97.8,
                     opt_mtu=True, scale_strength=True, plot_results=True)
```
Writes `<input>_optN<N_eval>[_strengthAdj].osim` next to the input file, a
`<output>_diagnostics/changeReport.txt` (per-muscle before/after value and
% change), and, with `plot_results=True`, diagnostic normalized-fiber-
length-vs-ROM plots (right leg only, one figure per hip_flexion/
hip_adduction/knee_angle/ankle_angle, one subplot per muscle spanning that
coordinate). Full docs in `deployment/optimised_model_mtu.py`'s docstring.

`scaled_model` need not have been produced by this package's own
`scale_model_manual.py` -- scale factors are *recovered* from the model's
own geometry (`deployment/infer_scale_factors.py`), so any model scaled
from the same generic reference model works, including standard
marker-based OpenSim `ScaleTool` scaling.

**To apply an already-fitted model without installing OpenSim** -- e.g.
handing this capability to someone who only needs to process their own
scaled subjects -- use `../minimalDeployment/` instead: a standalone
script that reads/edits the `.osim` as XML directly (no OpenSim API, no
extra dependencies beyond the Python standard library). See
`../minimalDeployment/README.md`.

## Adding a new OpenSim model

Everything in `optimizer/`, `scaling/`, `fitting/`, `strength/`,
`deployment/`, and `run_training_pipeline.py`/`run_fitting.py` is
model-agnostic -- it derives what it needs (which muscles exist, which
joints they span, coordinate ranges) from the model file and from `cfg`
itself. Adding a model means writing one new `config/config_<model>.py`;
use `config/config_gait2392.py` as a worked example alongside
`config_rajagopal2023.py`.

### `cfg` fields to set

1. **`model_name`, `reference_model_path`, `output_dir`** --
   `reference_model_path` is the generic (unscaled) `.osim` for this
   model; `output_dir` is conventionally `Results/<model_name>`.
2. **`handsfield_coeff_file`** -- a Handsfield et al. (2014) coefficients
   file (`MuscleNames`/`b1`/`b2` columns) matching this model's muscle
   naming. Needed for strength scaling (not for `opt_mtu` alone).
3. **`muscle_suffix`** -- right-leg name suffix (usually `'_r'`).
4. **`exclude_muscles`** -- right-leg muscle names to keep out of the
   optimizer, and so out of training, fitting and `opt_mtu`, e.g. ones
   whose wrapping/geometry you don't trust for the optimizer's grid
   sampling. Empty by default. Strength scaling does not use this list: it
   covers every muscle the Handsfield coefficients file has a row for.
5. **`scale_groups`** -- one entry per independently-sampled scale factor:
   `name`, `bodies` (OpenSim body names it's applied to), `axis` (`'X'`/
   `'Y'`/`'Z'` for an anisotropic single-axis factor like the pelvis,
   `'XYZ'` for an isotropic one), `measure_joint`/`measure_frame`
   (`'parent'`/`'child'`) -- the joint whose offset-frame geometry
   `deployment/infer_scale_factors.py` uses to *recover* this group's
   scale factor from an arbitrary already-scaled model after the fact.
   Pick a joint rigidly attached to the body being measured, on the side
   that doesn't move as a *different* scale group's body scales.
   - **This step needs your own judgment, it isn't automatic**: decide
     whether any secondary body (e.g. a patella, a talus) should be
     lumped into a neighboring segment's scale factor rather than left at
     scale=1, to avoid a geometric discontinuity at the joint between
     them. Look at the new model's body list for anything analogous
     before writing `scale_groups`.
6. **`contralateral_suffix`** -- `ContralateralSuffix(right='_r',
   left='_l')` (or whatever the model actually uses).
7. **`joint_column_map`** -- for every joint any leg muscle might span
   (dict, joint name -> list of `scale_column_order` entries), which
   scale factors are relevant. Used both to group muscles for the
   optimizer's grid sampling and to decide which columns are non-zero in
   each muscle's fitted regression row
   (`fitting/relevant_scale_columns.py`). Derive from the model's own
   joint chain (pelvis -> femur -> tibia -> foot).
8. **`scale_column_order`** -- the fixed column layout every fitted
   coefficient row gets zero-padded to = the right-side `scale_groups`
   names, in order.
9. **`model_size_range`, `ranges`** -- sampling ranges. `ranges` is
   *relative to* a per-sample `model_size_range` draw, not absolute -- see
   the comment in `config_rajagopal2023.py` for the exact math. Your own
   call on what's physiologically reasonable for the new model's
   population.
10. **`sample_column_order = cfg.scale_column_order`**.
11. **`coordinate_range_overrides_deg`** -- optional dict (coordinate
    name -> `(min, max)` in **degrees**), narrows/widens the optimizer's
    grid-sampling range-of-motion per coordinate instead of using the
    model's own `<range>`. Empty by default (use the model's own ranges
    everywhere).
12. **`N`, `rng_seed`, `N_eval`, `keep_intermediate_models`,
    `max_workers`** -- see the inline comments in
    `config_rajagopal2023.py`; `N_eval=12` is a reasonable starting
    default for grid resolution.

### Run it

```python
run_training_pipeline(cfg)
run_fitting(cfg)
```

### Adding the new model to `minimalDeployment/`

Once `run_fitting(cfg)` has produced
`Results/<model>/LinearModels/MTU_muscle_coefficients.csv`, use
`deployment/build_minimal_deployment_package.py` to copy/convert
everything `../minimalDeployment/` needs into
`../minimalDeployment/coefficients/<cfg.model_name>/` (fitted
coefficients, Handsfield coefficients converted from xlsx to CSV, the
reference model, and a `config.json` distilled from `cfg`).

**Important caveat it does NOT check for you**: `minimalDeployment`'s
XML-based scale-factor recovery assumes the OpenSim 4.x `Frames`-based
`.osim` schema (`<PhysicalOffsetFrame>`, `<socket_parent_frame>`, etc.),
with every `scale_groups[i].measure_joint`/`measure_frame` frame attached
*directly* to its body (no intermediate offset-frame chain). Check your
new model's relevant joint/frame XML by hand before trusting the packaged
output; if the schema doesn't match, either generalize the frame-walking
in `../minimalDeployment/`'s scripts, or distribute
`deployment/optimised_model_mtu.py` instead for that model (requires the
recipient to have OpenSim installed).
