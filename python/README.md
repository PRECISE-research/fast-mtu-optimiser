# MTU Discrete-Variable Linear Surrogates -- Python

Full Python port of the MATLAB pipeline in [`../matlab/`](../matlab/README.md),
using the real OpenSim Python API (not the dependency-free, XML-only
[`minimalDeployment/python/`](../minimalDeployment/README.md) script, which
only applies an *already-fitted* model). This folder can do everything the
MATLAB pipeline can: generate training data, fit the linear surrogates, and
deploy a fitted model to a new scaled subject, including the diagnostic ROM
plots.

Both implementations are kept side by side and are functionally
equivalent -- see "Verification against MATLAB" below for exactly how
closely, and read [`../matlab/README.md`](../matlab/README.md) first if you
want the conceptual explanation of what this pipeline does and why; it
isn't repeated here.

## Environment setup (conda)

```bash
conda env create -f python/environment.yml
conda activate mtu-surrogates-opensim
python -c "import opensim; print(opensim.__version__)"   # sanity check
```

This creates a **new** environment named `mtu-surrogates-opensim` -- it does
not touch any other environment on your machine.

### Why OpenSim+Python environments are fiddly, and how this one avoids it

OpenSim's Python bindings are compiled against a specific NumPy ABI (the
`opensim` conda-forge/`opensim-org` package build string, e.g.
`py312np20`, literally means "Python 3.12, built against the NumPy 2.0
ABI"). If your environment's NumPy version drifts from what the installed
`opensim` build expects -- which is exactly what happens if you `pip
install numpy` afterwards, or let a dependency solver silently upgrade it --
`import opensim` either fails outright or (worse) crashes/misbehaves at
runtime in ways that are hard to trace back to the real cause. This is the
single most common source of the "strict dependency requirements and
incompatible packages" pain the OpenSim Python API is known for.

`python/environment.yml`'s version/channel pins (`opensim=4.5.2` from the
`opensim-org` channel, `numpy=2.0.*`) mirror an independently-maintained,
already-working OpenSim conda environment on this machine
(`theia2sim-opensim`, used for an unrelated project) rather than being
picked from scratch -- i.e. they're a combination already confirmed to
resolve and run correctly, not a guess.

If `conda env create` ever fails to solve, or a fresh `opensim` version
release breaks this:
1. Try creating an environment with *only* `python` and `opensim` pinned
   first (`conda create -n test-opensim python=3.12 opensim=4.5.2 -c
   opensim-org -c conda-forge`), confirm `import opensim` works, and only
   then add the rest of this project's dependencies -- narrows down whether
   opensim itself or a later package is the problem.
2. Check what NumPy version the `opensim` build string implies (the
   `pyXXXnpYY` suffix in `conda list`'s Build column) and pin NumPy to
   match, not the other way around.
3. As a last resort, `conda list -n theia2sim-opensim` (or whatever
   working OpenSim environment you already have) and match its exact
   versions/channels for `python`/`opensim`/`numpy` -- a known-working
   combination beats guessing at a fresh one.

## Repo layout

```
python/
  environment.yml           conda env spec (mtu-surrogates-opensim)
  config/                    per-model config -- config_rajagopal2023.py, config_gait2392.py.
                             The ONLY files that should differ between models.
  opensim_utils/             joint-topology helpers (which joints a muscle spans,
                             independent-coordinate resolution for constrained coordinates)
  scaling/                   Latin Hypercube sample generation + manual anisotropic/
                             isotropic model scaling (scale_model_manual.py)
  optimizer/                 vectorized, cached, grouped muscle-parameter optimizer
                             (equivalent to matlab/optimizer/, see "Verification" below)
  extraction/                per-sample muscle parameter extraction
  fitting/                   linear surrogate fitting (AIC-based linear/quadratic
                             model selection per muscle, statsmodels OLS) + diagnostic plots
  strength/                  Handsfield strength scaling
  deployment/                apply an already-fitted surrogate to a new scaled model
                             (optimised_model_mtu.py, incl. ROM diagnostic plots),
                             scale-factor recovery, minimalDeployment package builder
  determine_samples_to_process.py, run_training_pipeline.py, run_fitting.py, main.py
                             orchestration -- same three-stage flow as the MATLAB pipeline
  tests/                     cross-language verification scripts (see below)
```

Every module's docstring names the exact MATLAB file it ports.

## Quick start: run the pipeline for an existing model (Rajagopal2023)

```python
from config.config_rajagopal2023 import config_rajagopal2023
from run_training_pipeline import run_training_pipeline
from run_fitting import run_fitting

cfg = config_rajagopal2023()
run_training_pipeline(cfg)   # -> Results/Rajagopal2023/discreteVariables/sample_<id>.csv (resumable)
run_fitting(cfg)             # -> Results/Rajagopal2023/LinearModels/MTU_muscle_coefficients.csv + diagnostics
```

Or just run `python main.py` (mirrors `matlab/main.m`) from inside `python/`.
`Results/Rajagopal2023/` is shared with the MATLAB pipeline -- both write
the exact same file layout, so either one can pick up where the other left
off (`run_training_pipeline`'s resume logic checks recorded scale factors
per sample regardless of which language wrote them).

### `run_training_pipeline` resume behavior

```python
run_training_pipeline(cfg, mode="resume")   # default
run_training_pipeline(cfg, mode="recreate")
```
Same semantics as `matlab/runTrainingPipeline.m` -- see its docstring /
`../README.md`. `mode="resume"` only (re)generates samples whose
`discreteVariables/sample_<id>.csv` is missing or stale relative to the
current `cfg`.

**Parallelization**: MATLAB's `parfor` becomes Python's
`concurrent.futures.ProcessPoolExecutor` -- each worker is a separate OS
process with its own `opensim` import and Model loads, same memory-scaling
caveat as the MATLAB version (peak memory scales roughly with worker
count). Set `cfg.max_workers` to cap it; `None` uses
`ProcessPoolExecutor`'s own default (`os.cpu_count()`).

**Performance note**: per-sample, `build_reference_cache` (a one-time cost
for the whole run) and `optim_muscle_params_cached` each took on the order
of several minutes for Rajagopal2023's 36-muscle, 5-group setup on this
machine, in per-call Python/OpenSim-API overhead rather than anything
algorithmic -- OpenSim's Python bindings incur real per-call marshaling
cost, and this pipeline calls them in tight per-grid-point Python loops
(`optimizer/sample_grouped_quantities.py`). This is inherent to doing this
much fine-grained OpenSim API work from Python rather than a bug; it means
a full `cfg.N=100` training run's wall-clock time benefits proportionally
more from `cfg.max_workers` parallelism here than the MATLAB version does.
If you need this faster, batching/vectorizing the grid-point loop (or
reducing `cfg.N_eval`) would be the place to look -- out of scope for this
port, which prioritized matching the MATLAB pipeline's behavior exactly
over optimizing it further.

### Applying a fitted model to a new subject

```python
from deployment.optimised_model_mtu import optimised_model_mtu

optimised_model_mtu("scaled_test.osim", "Raja", height=1.75, mass=97.8,
                     opt_mtu=True, scale_strength=True, plot_results=True)
```
Same behavior, output filename convention, and change-report format as
`matlab/deployment/optimisedModelMTU.m` (full docs in
`deployment/optimised_model_mtu.py`'s docstring) -- including the
diagnostic ROM/normalized-fiber-length plots (`plot_results=True`), since
this version has the real OpenSim API available (unlike
`minimalDeployment/python/`, which is XML-only and can't simulate).

## Adding a new OpenSim model

Same process as the MATLAB pipeline (`../README.md`'s "Adding a new OpenSim
model" section) -- write one new `config/config_<model>.py` following
`config/config_gait2392.py`'s pattern; nothing else in `python/` should need
to change. Sanity-check a new config against real scaled test models before
a full run using `tests/verify_optimizer_against_matlab.py` as a template
(swap in your own hand-picked scale-factor rows and reference model).

## Verification against MATLAB

This machine has both MATLAB (R2023a, OpenSim MATLAB API on path) and the
`mtu-surrogates-opensim` conda environment, so the Python port was checked
against live MATLAB runs rather than by code review alone. Three targeted
cross-checks (not a full production rerun -- see `tests/`):

1. **Fitting logic** (`tests/verify_fitting_against_matlab.py`) -- refits
   the exact, already-committed MATLAB-generated training samples
   (`Results/Rajagopal2023/discreteVariables/sample_*.csv`, 100 rows) with
   `fitting/fit_linear_surrogates.py` and diffs every coefficient against
   the already-committed MATLAB-fit
   `Results/Rajagopal2023/LinearModels/MTU_muscle_coefficients.csv`.
   **Result:** all 72 muscle x output rows matched, 0/72 AIC-based
   linear/quadratic selection disagreements, max relative coefficient
   difference **2.0e-8** (i.e. floating-point noise, not a real
   discrepancy) -- statsmodels' OLS+AIC reproduces MATLAB's `fitlm` to
   numerical precision.

2. **Deployment (OpenSim API, both languages, same input)**
   (`tests/verify_deployment_against_matlab.py`) -- runs
   `matlab/deployment/optimisedModelMTU.m` via `matlab -batch` and
   `deployment/optimised_model_mtu.py` on independent copies of
   `matlab/scaled_test.osim`, diffing the resulting per-muscle
   OptimalFiberLength/TendonSlackLength/MaxIsometricForce change reports.
   **Result:** all 216 muscle x property rows matched (36 muscles x 2 legs
   x 3 properties), relative difference **0.0** -- exact bit-for-bit
   agreement between the MATLAB and Python deployment output on this test
   model.

3. **Optimizer (OpenSim API, both languages)**
   (`tests/verify_optimizer_against_matlab.py`) -- scales
   `models/RajagopalLaiUhlrich2023.osim` with a hand-picked scale-factor row
   via both languages' `scale_model_manual` + `optim_muscle_params_cached`,
   diffing per-muscle OptimalFiberLength/TendonSlackLength (same tolerance
   `matlab/optimizer/validateOptimizer.m` itself uses, 1e-4 relative).
   **Result:** all 36 muscles matched, max relative difference **3.1e-5**
   (OFL) / **3.0e-6** (TSL) -- well within tolerance. (Trimmed from 3 rows
   to 1: a long single MATLAB `-batch` session doing repeated
   `buildReferenceCache`/`scaleModelManual`/`optimMuscleParams_cached` calls
   back-to-back crashed MATLAB's JVM after ~20-30 min of sustained OpenSim
   JNI calls -- a MATLAB-environment resource issue, not a Python-port bug;
   see the comment in `tests/matlab_verify_optimizer.m`.)

Run any of these yourself from `python/`:
```bash
"C:\Users\<you>\Miniconda3\envs\mtu-surrogates-opensim\python.exe" tests\verify_<name>.py
```
Prefer invoking the environment's `python.exe` directly over `conda run -n
mtu-surrogates-opensim python ...` -- on Windows, `conda run` was observed to
silently swallow the child process's stdout/stderr (including Python
tracebacks) when piped, which made real failures look like empty/hung output
during development. They need MATLAB on `PATH` in addition to the conda env.

### Two real bugs these cross-checks caught (both fixed)

Worth recording since they're easy to reintroduce if this code is ever
refactored -- both are the same underlying class of mistake, not obvious
from a code review, and neither raised a Python exception:

- **SWIG object-lifetime / temporary-value bugs**, where an OpenSim Python
  binding call chains straight through a temporary object without binding
  it to a variable. Two instances found:
  1. `scale_model_manual.py`: `osim.ScaleTool().getModelScaler()` -- the
     `ModelScaler` returned lives inside the `ScaleTool`; with no Python
     reference keeping the `ScaleTool` alive, it (and the memory
     `model_scaler` pointed into) could be freed before use, crashing the
     whole process with **no Python traceback** (an OS-level exit code).
  2. `deployment/infer_scale_factors.py`:
     `frame.findTransformInBaseFrame().p()` -- `.p()` returns a `Vec3` view
     into the temporary `Transform`; with the `Transform` unreferenced, it
     could be garbage-collected before `.p()`'s result was read, silently
     returning **stale/reused memory instead of raising** -- this one was
     far more dangerous than the crash, because it didn't fail loudly: it
     just intermittently returned scale factor 1.0 (or other wrong values)
     depending on unrelated memory-allocation timing elsewhere in the
     process, exactly the kind of bug a single quick test run can miss
     entirely. Caught by cross-check 2 showing predicted values for the
     left and right legs come out suspiciously bit-identical for
     hip-only muscles, which shouldn't happen on an asymmetrically-scaled
     model.

  Fix in both cases: bind the intermediate object to a Python variable
  before extracting anything from it, so it stays alive for the rest of
  the enclosing statement.
- **`Model.print(path)` doesn't exist in the Python API** -- MATLAB's
  OpenSim binding exposes `model.print(path)`; the Python binding's
  equivalent is `model.printToXML(path)`. A plain `AttributeError`, easy to
  catch, listed here mainly because it's a good example of a MATLAB/Python
  OpenSim-API naming difference to watch for elsewhere if you extend this
  port.

### Known, expected divergence: training-sample generation

`scaling/lhs_samples.py` uses `scipy.stats.qmc.LatinHypercube` instead of
MATLAB's `lhsdesign` -- both produce valid, per-column-stratified Latin
Hypercube designs over the same ranges, but they are **different
algorithms**, so the same `cfg.rng_seed` will NOT draw the same sample set
in both languages. This only matters if you need Python to regenerate
MATLAB's exact historical training set (it won't); it doesn't affect
correctness, which is why cross-check 1 above instead re-fits the *existing*
MATLAB samples rather than regenerating new ones. A freshly-run Python
`run_training_pipeline` and a freshly-run MATLAB `runTrainingPipeline` will
each independently produce a valid but different training set and,
downstream, a fitted model with the same accuracy characteristics but
different exact coefficients -- both are equally "correct" surrogates, just
not byte-identical.
