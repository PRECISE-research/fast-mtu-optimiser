# MTU Discrete Surrogates -- Minimal Deployment

Apply a pre-fitted linear surrogate to an already-scaled OpenSim model to set
`OptimalFiberLength`/`TendonSlackLength` (replacing the slow Modenese et al. (2016)
muscle parameter optimisation)
and/or `MaxIsometricForce` (Handsfield strength scaling) -- **without needing
the OpenSim API or the rest of this repository installed**.

Both the MATLAB and Python versions read and edit the `.osim` file directly
as XML instead of simulating with OpenSim. That means there's no way to run
`equilibrateMuscles` or query muscle geometry dynamically, so **there is no
plotting here** -- if you need the diagnostic ROM/fiber-length plots, use
`matlab/deployment/optimisedModelMTU.m` in the full repo (requires MATLAB +
OpenSim installed) instead. Everything else -- the regression application and
Handsfield strength scaling -- is verified to produce **bit-identical**
results to the full-repo version (cross-checked against scaled test models).

Currently ships fitted coefficients for **Rajagopal2023** only (`gait2392`
has not been trained/fit yet in the parent project -- see `Currently
supported models` below).

## Folder layout

```
minimalDeployment/
├── matlab/
│   └── optimiseModelMTU.m          -- standalone, base MATLAB only, no toolboxes
├── python/
│   └── optimise_model_mtu.py       -- standalone, Python 3.9+ standard library only
└── coefficients/
    └── Rajagopal2023/
        ├── config.json                          -- joint/frame names for scale-factor recovery
        ├── MTU_muscle_coefficients.csv           -- fitted Fopt/Tsl regression
        ├── handsfieldRegressionCoefficients.csv  -- Handsfield b1/b2 per muscle
        └── referenceModel.osim                   -- unscaled generic model (scale-factor baseline)
```

Give someone the whole `minimalDeployment/` folder (or just `matlab/` +
`coefficients/`, or `python/` + `coefficients/` if they only need one
language) -- everything each script needs is inside it. No other part of
this repository is required.

## Requirements

- **MATLAB**: R2016b or newer (for `jsondecode`). No toolboxes -- `readtable`,
  `jsondecode`, `xmlread`/`xmlwrite` are all base MATLAB.
- **Python**: 3.9+. Standard library only (`json`, `csv`, `xml.etree.ElementTree`,
  `argparse`) -- nothing to `pip install`.

## Usage

### MATLAB

```matlab
addpath('minimalDeployment/matlab')
optimiseModelMTU('subject01_scaled.osim', 'Rajagopal2023', 1.75, 72, true, true)
```

```
optimiseModelMTU(scaledModelPath, modelType, height, mass, optMTU, scaleStrength, coeffDir)
```
- `scaledModelPath` -- path to a scaled `.osim` file (any scaling process, as
  long as it's a geometrically-scaled variant of the same generic model the
  coefficients were fit on -- this project's own scaling, or standard
  OpenSim ScaleTool marker-based scaling, both work).
- `modelType` -- `'Rajagopal2023'` (selects `coeffDir/<modelType>/`).
- `height`, `mass` -- subject height (m) / mass (kg). Required only if
  `scaleStrength` is true; pass `[]` otherwise.
- `optMTU` -- default `true`.
- `scaleStrength` -- default `true`.
- `coeffDir` -- default: the `coefficients` folder shipped next to this script.

### Python

As a library:
```python
import sys
sys.path.insert(0, "minimalDeployment/python")
from optimise_model_mtu import optimise_model_mtu

optimise_model_mtu("subject01_scaled.osim", "Rajagopal2023",
                    height=1.75, mass=72, opt_mtu=True, scale_strength=True)
```

From the command line:
```bash
python optimise_model_mtu.py subject01_scaled.osim --model-type Rajagopal2023 --height 1.75 --mass 72
```
Use `--no-opt-mtu` / `--no-scale-strength` to disable either step; run
`python optimise_model_mtu.py --help` for the full option list.

## Output

`<input name>[_optN<N_eval>][_strengthAdj].osim` is written next to the input
file (e.g. `subject01_scaled_optN12_strengthAdj.osim`), plus a
`<output name>_diagnostics/changeReport.txt` listing the before/after value
and % change for every muscle (both legs) and property actually touched.
`Fopt`/`Tsl` are set for the muscles the fitted coefficients cover;
`MaxIso` for every muscle the Handsfield coefficients have a row for, which
for Rajagopal2023 includes the long toe flexors and extensors (`edl`, `ehl`,
`fdl`, `fhl`) that the surrogate was not fitted for. E.g.:

```
glmax1_r             Fopt          +2.1%       0.121101       0.123622
```

This report is also printed to the console.

## How scale factors are recovered without the OpenSim API

The regression needs to know how much the input model was scaled relative to
the generic reference model -- but a scaled `.osim` file doesn't store "this
body was scaled by X" anywhere queryable. The full-repo version recovers this
by comparing joint-offset frame geometry via OpenSim's
`Joint.getParentFrame().findTransformInBaseFrame()`. This package
reimplements the same idea by walking the joint's
`<socket_parent_frame>`/`<socket_child_frame>` reference to the matching
`<PhysicalOffsetFrame>` element (scoped to search *within that joint only* --
frame names like `femur_r_offset` are reused with different offsets by more
than one joint in this model, e.g. both `hip_r` and `walker_knee_r`) and
reading its `<translation>`. This is valid because every frame used for
scale-factor recovery here is attached directly to its body (no chain
through another offset frame first) -- verified against
`RajagopalLaiUhlrich2023.osim`.

## Currently supported models

Only `Rajagopal2023` has fitted coefficients right now. To add another model
(e.g. once `gait2392` has been trained in the parent project), from the
parent repo run:
```matlab
cfg = config_<modelType>();
runTrainingPipeline(cfg);
runFitting(cfg);
buildMinimalDeploymentPackage(cfg);  % writes coefficients/<modelType>/ here
```
See the parent repo's top-level `README.md` ("Adding a new OpenSim model")
for the full walkthrough, and `matlab/deployment/buildMinimalDeploymentPackage.m`'s
header for exactly what it writes. Note this package's XML parsing assumes
the OpenSim 4.x `Frames`-based `.osim` schema (`<PhysicalOffsetFrame>`,
`<socket_parent_frame>`, etc.), with every relevant frame attached directly
to its body -- the bundled `gait2392.osim` in the parent repo predates this
(OpenSim 2.3 schema) and would need the XML-parsing helpers here adapted
first, not just a new coefficients folder; `buildMinimalDeploymentPackage.m`
does not check this for you.
