# MTU Discrete-Variable Linear Surrogates

Replaces two slow, per-subject OpenSim post-scaling processes with fast linear
regression surrogates fit once per generic model:

1. **Muscle parameter optimization** -- the method of Modenese et al. (2016),
   which builds on Winby et al. (2008), and is called the "LucasOptimizer" in
   this repository. It corrects `OptimalFiberLength`/`TendonSlackLength` after
   a model is scaled, so muscles still operate on a sensible region of the
   force-length curve.
2. **Handsfield strength scaling** -- sets `MaxIsometricForce` from subject
   height/mass and Handsfield et al. (2014) muscle-volume regression. This
   one stays a fast, closed-form calculation applied directly (never needed a
   surrogate -- see `matlab/strength/scaleStrengthHandsfield.m`).

The workflow: randomly scale many copies of a generic OpenSim model, run the
real (but vectorized/cached, see below) optimizer on each, fit a linear (or,
where justified, quadratic) model of each muscle's optimized parameters
against the body scale factors, then apply that fit **instantly** to any new
scaled model instead of re-running the optimizer per subject.

## MATLAB and Python

This pipeline is available in two implementations, kept side by side:
- **[`matlab/`](matlab/)** -- documented below.
- **[`python/`](python/README.md)** -- uses the OpenSim Python API; see its
  own README for installation and usage.

Both read/write the same `Results/<model>/` file layout, so either can pick
up training data or a fitted model the other produced. Everything below
this point documents the MATLAB pipeline; see `python/README.md` for the
Python equivalent of every command shown here.

(`minimalDeployment/` is a separate, smaller thing: standalone MATLAB +
Python scripts that only *apply* an already-fitted model, without the
OpenSim API or the rest of this repo -- see its own README.)

## Status of the bundled models

| Model | Fitted surrogate | Status |
|---|---|---|
| RajagopalLaiUhlrich2023 | `Results/Rajagopal2023/`, `minimalDeployment/` | Fully trained. Recommended for use. |
| Catelli (high hip flexion) | `Results/Catelli/` (Python config only) | Pilot fit from 20 samples. Not yet validated. |
| gait2392 | none | Config drafted but not yet run. |

## Requirements

- **MATLAB pipeline:** MATLAB with the OpenSim 4.x API set up, and the
  Statistics and Machine Learning Toolbox (`fitlm`). The Parallel Computing
  Toolbox is used by `runTrainingPipeline` (`parfor`); without it, the loop
  runs serially.
- **Python pipeline:** the conda environment in
  [`python/environment.yml`](python/environment.yml) (Python 3.12,
  OpenSim 4.5.2). See [`python/README.md`](python/README.md).
- **`minimalDeployment/`:** base MATLAB R2016b or later, or Python 3.9+ with
  only the standard library. OpenSim is not needed.

## Repo layout

```
matlab/
  config/                  per-model config -- config_Rajagopal2023.m, config_gait2392.m.
                           The ONLY files that should differ between models; see
                           "Adding a new OpenSim model" below.
  scaling/                 Latin Hypercube sample generation + manual anisotropic/
                           isotropic model scaling (scaleModelManual.m)
  optimizer/               vectorized, cached, grouped reimplementation of the
                           LucasOptimizer (~10-15x faster, validated to ~1e-6
                           against the untouched vendor original -- see
                           validateOptimizer.m)
  strength/                Handsfield strength scaling (scaleStrengthHandsfield.m)
  extraction/               per-sample muscle parameter extraction
  fitting/                  linear surrogate fitting (AIC-based linear/quadratic
                           model selection per muscle) + diagnostic plots
  deployment/               apply an already-fitted surrogate to a new scaled model
                           (optimisedModelMTU.m), scale-factor recovery
                           (inferScaleFactors.m), and building the standalone
                           minimalDeployment/ package (buildMinimalDeploymentPackage.m)
  vendor/lucas_optimiser/  untouched third-party baseline, kept ONLY as the
                           correctness reference for matlab/optimizer/ (Apache 2.0
                           -- see LICENSE.txt/NOTICE.txt there)
  runTrainingPipeline.m    orchestrates: LHS sample -> scale -> optimize -> extract,
                           in parallel (parfor), resumable
  runFitting.m             fits the surrogate from Results/<model>/discreteVariables/*.csv
  main.m                   example end-to-end script for Rajagopal2023
minimalDeployment/          standalone MATLAB + Python packages that apply an
                           already-fitted model WITHOUT the OpenSim API or the
                           rest of this repo -- for handing to people who just
                           need to apply a fitted model. See its own README.
models/                     generic (unscaled) reference .osim models --
                           RajagopalLaiUhlrich2023.osim, gait2392.osim.
                           Referenced by cfg.referenceModelPath in
                           matlab/config/config_<model>.m.
handsfieldCoefficients/     Handsfield et al. (2014) muscle-volume regression
                           coefficients (xlsx, one file per model's muscle
                           naming convention). Referenced by
                           cfg.handsfieldCoeffFile. Not to be confused with
                           minimalDeployment/coefficients/, which holds this
                           project's own FITTED regression output for
                           distribution, not Handsfield's source coefficients.
Results/<model>/            generated outputs (sampleLog.csv, discreteVariables/,
                           LinearModels/). Committed so the already-fitted models
                           (currently Rajagopal2023) are usable straight from a
                           clone -- LinearModels/MTU_muscle_coefficients.csv is
                           what optimisedModelMTU.m and minimalDeployment/ actually
                           consume; discreteVariables/ + sampleLog.csv are the raw
                           training samples, kept for reproducibility/re-fitting
                           without re-running the pipeline below from scratch.
```

## Quick start: run the pipeline for an existing model (Rajagopal2023)

```matlab
cfg = config_Rajagopal2023();
runTrainingPipeline(cfg);   % -> Results/Rajagopal2023/discreteVariables/sample_<id>.csv (resumable)
runFitting(cfg);            % -> Results/Rajagopal2023/LinearModels/MTU_muscle_coefficients.csv + diagnostics
```
See `matlab/main.m` for a complete working example, including applying the result.

### `runTrainingPipeline` resume behavior

```matlab
runTrainingPipeline(cfg, mode)
```
- `mode = 'resume'` (default if omitted) -- only (re)generates samples whose
  `discreteVariables/sample_<id>.csv` is missing, or whose recorded scale
  factors don't match what the current `cfg` would produce for that
  SampleID (flags + regenerates those -- e.g. after changing `cfg.N`,
  `cfg.ranges`, `cfg.modelSizeRange`, or `cfg.rngSeed`). If everything already
  matches, returns immediately without building the reference cache or
  starting a parallel pool.
- `mode = 'recreate'` -- ignores what's on disk and regenerates every sample.

Each sample is a full scale -> optimize -> extract cycle, run across a
`parfor` pool. `cfg.maxWorkers` caps the pool size if you hit memory
pressure -- each worker is a separate MATLAB+JVM process plus its own
OpenSim `Model` loads, so peak memory scales roughly with worker count.

### Applying a fitted model to a new subject

```matlab
optimisedModelMTU(scaledModelPath, 'Raja', height, mass, true, true, false)
```
Full docs in the function's own header comment
(`matlab/deployment/optimisedModelMTU.m`). Writes
`<input>_optN<N_eval>[_strengthAdj].osim` next to the input file, a
`<output>_diagnostics/changeReport.txt` (per-muscle before/after value and %
change), and, with the 7th argument `plotResults=true`, diagnostic
normalized-fiber-length-vs-ROM plots (right leg only, one figure per
hip_flexion/hip_adduction/knee_angle/ankle_angle, one subplot per muscle
spanning that coordinate). Requires MATLAB + OpenSim installed, and this repo
on the path.

**To hand this capability to someone without OpenSim or this repo** -- e.g.
a collaborator who just wants to apply an already-fitted model to their own
scaled subjects -- use `minimalDeployment/` instead: standalone MATLAB and
Python versions of the same regression-application + strength-scaling steps,
reading/editing the `.osim` as XML directly instead of using the OpenSim API.
No plotting (that needs live simulation), but everything else is verified
bit-for-bit identical to `optimisedModelMTU.m`'s output. See
`minimalDeployment/README.md` for usage, and "Adding a new OpenSim model"
below for how to add a model's coefficients to that package once fitted.

## Adding a new OpenSim model

Everything in `matlab/optimizer/`, `matlab/scaling/`, `matlab/fitting/`,
`matlab/strength/`, `matlab/deployment/`, and `runTrainingPipeline.m`/`runFitting.m`
is model-agnostic -- it derives what it needs (which muscles exist, which
joints they span, coordinate ranges) from the model file and from `cfg`
itself. Adding a model means writing one new `matlab/config/config_<model>.m`,
nothing else. Use `matlab/config/config_gait2392.m` as a second worked example
(drafted but not yet run/trained) alongside `config_Rajagopal2023.m`.

### `cfg` fields to set

1. **`modelName`, `referenceModelPath`, `outputDir`** -- `referenceModelPath`
   is the generic (unscaled) `.osim` for this model; `outputDir` is
   conventionally `Results/<modelName>`.
2. **`handsfieldCoeffFile`** -- a Handsfield et al. (2014) coefficients file
   (`MuscleNames`/`b1`/`b2` columns) matching this model's muscle naming. If
   one doesn't already exist for the new model, it needs sourcing/deriving
   first -- strength scaling can't run without it (though `optMTU` alone can).
3. **`muscleSuffix`** -- right-leg name suffix (usually `'_r'`).
4. **`excludeMuscles`** -- right-leg muscle names (this suffix) to keep out
   of the optimizer, and so out of training, fitting and `optMTU`, e.g. ones
   whose wrapping/geometry you don't trust for the optimizer's grid
   sampling. Empty by default. Strength scaling does not use this list: it
   covers every muscle the Handsfield coefficients file has a row for.
5. **`scaleGroups`** -- one entry per independently-sampled scale factor:
   `name`, `bodies` (OpenSim body names it's applied to), `axis` (`'X'`/`'Y'`/`'Z'`
   for an anisotropic single-axis factor like the pelvis, `'XYZ'` for an
   isotropic one), `measureJoint`/`measureFrame` (`'parent'`/`'child'`) -- the
   joint whose offset-frame geometry `matlab/deployment/inferScaleFactors.m`
   uses to *recover* this group's scale factor from an arbitrary already-scaled
   model after the fact. Pick a joint rigidly attached to the body being
   measured, on the side that doesn't move as a *different* scaleGroup's body
   scales.
   - **This step needs your own judgment, it isn't automatic**: decide
     whether any secondary body (e.g. a patella, a talus) should be lumped
     into a neighboring segment's scale factor rather than getting left at
     scale=1, to avoid a geometric discontinuity at the joint between them.
     (Rajagopal2023: `patella_r` scales with `femur_r`'s factor; `talus_r`
     scales with `foot_r`'s factor, i.e. grouped with `calcn_r`/`toes_r`.)
     Look at the new model's body list for anything analogous before writing
     `scaleGroups`.
6. **`contralateralSuffix`** -- `struct('right','_r','left','_l')` (or
   whatever the model actually uses).
7. **`jointColumnMap`** -- for every joint any leg muscle might span
   (`containers.Map`, joint name -> cell array of `scaleColumnOrder` entries),
   which scale factors are relevant. Used both to group muscles for the
   optimizer's grid sampling and to decide which columns are non-zero in each
   muscle's fitted regression row (`matlab/fitting/getRelevantScaleColumns.m`).
   Derive from the model's own joint chain (pelvis -> femur -> tibia -> foot).
8. **`scaleColumnOrder`** -- the fixed column layout every fitted coefficient
   row gets zero-padded to = the right-side `scaleGroups` names, in order.
9. **`modelSizeRange`, `ranges`** -- sampling ranges. `ranges` is *relative to*
   a per-sample `modelSizeRange` draw, not absolute -- see the extensive
   comment in `config_Rajagopal2023.m` for the exact math. Your own call on
   what's physiologically reasonable for the new model's population.
10. **`sampleColumnOrder = cfg.scaleColumnOrder`**.
11. **`coordinateRangeOverridesDeg`** -- optional `containers.Map` (coordinate
    name -> `[min max]` in **degrees**), narrows/widens the optimizer's
    grid-sampling range-of-motion per coordinate instead of using the model's
    own `<range>`. Empty `containers.Map('KeyType','char','ValueType','any')`
    to just use the model's own ranges everywhere.
12. **`N`, `rngSeed`, `N_eval`, `keepIntermediateModels`, `maxWorkers`** -- see
    the inline comments in `config_Rajagopal2023.m`; `N_eval=12` matches the
    original LucasOptimizer's default grid resolution and is a reasonable
    starting point.

### Before committing to a full run

Sanity-check the new config's optimizer output against the untouched vendor
baseline on a couple of manually-scaled test models:
```matlab
refCache = buildReferenceCache(cfg);
validateOptimizer(cfg, refCache, {testModelPath1, testModelPath2});
```
This reports per-muscle max absolute/relative OFL/TSL differences between
`matlab/vendor/lucas_optimiser/optimMuscleParams_os4.m` (untouched original) and
`matlab/optimizer/optimMuscleParams_cached.m` (the vectorized version everything
else uses) -- expect agreement to ~1e-6 or better before trusting a full
`cfg.N`-sample run.

### Run it

```matlab
runTrainingPipeline(cfg);
runFitting(cfg);
```

### Adding the new model to `minimalDeployment/`

Once `runFitting(cfg)` has produced
`Results/<model>/LinearModels/MTU_muscle_coefficients.csv`:
```matlab
buildMinimalDeploymentPackage(cfg);
```
This copies/converts everything `minimalDeployment/matlab/optimiseModelMTU.m`
and `minimalDeployment/python/optimise_model_mtu.py` need into
`minimalDeployment/coefficients/<cfg.modelName>/` (fitted coefficients,
Handsfield coefficients converted from xlsx to CSV, the reference model, and
a `config.json` distilled from `cfg`). See its own header comment for exactly
what gets written.

**Important caveat it does NOT check for you**: `minimalDeployment`'s
XML-based scale-factor recovery assumes the OpenSim 4.x `Frames`-based
`.osim` schema (`<PhysicalOffsetFrame>`, `<socket_parent_frame>`, etc.), with
every `scaleGroups(i).measureJoint`/`measureFrame` frame attached *directly*
to its body (no intermediate offset-frame chain). This holds for
RajagopalLaiUhlrich2023 (verified by inspection) but is **not** guaranteed
for an arbitrary new model -- the bundled `gait2392.osim`, for instance,
predates this schema entirely (OpenSim 2.3). Check your new model's relevant
joint/frame XML by hand before trusting `buildMinimalDeploymentPackage`'s
output; if the schema doesn't match, either generalize the frame-walking in
`minimalDeployment/matlab/optimiseModelMTU.m`/`python/optimise_model_mtu.py`
(it would need to walk a full parent-frame chain, i.e. reimplement
`findTransformInBaseFrame()`, not just read one `<translation>`), or
distribute `matlab/deployment/optimisedModelMTU.m` instead for that model
(requires the recipient to have OpenSim + this repo).

## Citation

If you use this repository, please cite it (see [`CITATION.cff`](CITATION.cff),
or GitHub's "Cite this repository" button) together with the methods it
implements:

- Modenese L, Ceseracciu E, Reggiani M, Lloyd DG (2016). Estimation of
  musculotendon parameters for scaled and subject specific musculoskeletal
  models using an optimization technique. *Journal of Biomechanics*
  49(2):141–148. [doi:10.1016/j.jbiomech.2015.11.006](https://doi.org/10.1016/j.jbiomech.2015.11.006)
- Winby CR, Lloyd DG, Kirk TB (2008). Evaluation of different analytical
  methods for subject-specific scaling of musculotendon parameters. *Journal
  of Biomechanics* 41(8):1682–1688. [doi:10.1016/j.jbiomech.2008.03.008](https://doi.org/10.1016/j.jbiomech.2008.03.008)
- Handsfield GG, Meyer CH, Hart JM, Abel MF, Blemker SS (2014).
  Relationships of 35 lower limb muscles to height and body mass quantified
  using MRI. *Journal of Biomechanics* 47(3):631–638. [doi:10.1016/j.jbiomech.2013.12.002](https://doi.org/10.1016/j.jbiomech.2013.12.002)

Please also cite the OpenSim model you use. The references for each bundled
model are in [`NOTICE`](NOTICE).

## Licence

The code in this repository is licensed under the
[Apache License 2.0](LICENSE). The vendored Muscle Parameter Optimization
Toolbox, the bundled OpenSim models, and the Handsfield coefficients keep their
own terms, listed in [`NOTICE`](NOTICE).

## Acknowledgements

Developed by Bradley Cornish within PRECISE at Griffith University.
