function cfg = config_Rajagopal2023()
% CONFIG_RAJAGOPAL2023  All model-specific settings for the RajagopalLaiUhlrich2023
% MTU discrete-variable surrogate pipeline. This is the only file that should need
% to change to point the pipeline (matlab/runTrainingPipeline.m, matlab/fitting/*) at a
% different model -- see config_gait2392.m for the second example.

projectRoot = fileparts(fileparts(fileparts(mfilename('fullpath'))));

cfg.modelName          = 'Rajagopal2023';
cfg.referenceModelPath = fullfile(projectRoot, 'models', 'RajagopalLaiUhlrich2023.osim');
cfg.outputDir          = fullfile(projectRoot, 'Results', 'Rajagopal2023');
cfg.handsfieldCoeffFile = fullfile(projectRoot, 'handsfieldCoefficients', 'handsfieldRegressionCoefficients_Rajagopal.xlsx');

% Right-leg muscle name suffix used to select the muscle subset to process.
cfg.muscleSuffix = '_r';

% Right-leg muscle names to keep out of the optimiser (by their '_r' name) --
% excluded from training data generation, fitting, AND optimisedModelMTU.m's
% optMTU (both legs), since those go through matlab/config/getLegMuscleNames.m.
% Strength scaling still covers them (matlab/strength/muscleNamesWithHandsfieldRow.m). Empty by
% default (process every leg muscle). Example: cfg.excludeMuscles = {'edl_r','ehl_r'};
cfg.excludeMuscles = {'edl_r','ehl_r','fdl_r','fhl_r'};

% --- Scale groups -----------------------------------------------------------
% Each entry is one independently-sampled scale factor. "bodies" lists every
% OpenSim body it is applied to (isotropically unless "axis" restricts it to a
% single axis, used only for the anisotropic pelvis).
% patella_r scales with femur_r (proximal neighbour); talus_r scales with the
% foot_r group (calcn_r/toes_r) per your correction -- keeps the ankle and knee
% joint centers geometrically consistent with their neighbouring segments.
%
% measureJoint/measureFrame: used by matlab/deployment/inferScaleFactors.m to
% *recover* a scale factor from an arbitrary already-scaled model (which
% doesn't retain "this body was scaled by X" anywhere) by comparing, in the
% named joint's measureFrame ('parent' or 'child') side, that frame's offset
% from the scaled body's own origin against the same offset in the unscaled
% reference model -- ratio (or per-axis ratio for pelvis) = scale factor.
% Each entry's body is the joint's measureFrame-side body, so the offset is
% expressed in that body's own frame (via findTransformInBaseFrame).
cfg.scaleGroups = struct('name', {}, 'bodies', {}, 'axis', {}, 'measureJoint', {}, 'measureFrame', {});
cfg.scaleGroups(end+1) = struct('name','pelvis_X', 'bodies',{{'pelvis'}},                     'axis','X',   'measureJoint','hip_r',         'measureFrame','parent');
cfg.scaleGroups(end+1) = struct('name','pelvis_Y', 'bodies',{{'pelvis'}},                     'axis','Y',   'measureJoint','hip_r',         'measureFrame','parent');
cfg.scaleGroups(end+1) = struct('name','pelvis_Z', 'bodies',{{'pelvis'}},                     'axis','Z',   'measureJoint','hip_r',         'measureFrame','parent');
cfg.scaleGroups(end+1) = struct('name','femur_r',  'bodies',{{'femur_r','patella_r'}},        'axis','XYZ', 'measureJoint','walker_knee_r', 'measureFrame','parent');
cfg.scaleGroups(end+1) = struct('name','tibia_r',  'bodies',{{'tibia_r'}},                    'axis','XYZ', 'measureJoint','ankle_r',       'measureFrame','parent');
cfg.scaleGroups(end+1) = struct('name','foot_r',   'bodies',{{'calcn_r','toes_r','talus_r'}}, 'axis','XYZ', 'measureJoint','mtp_r',         'measureFrame','parent');

% Suffix substitution used to mirror a right-side scaleGroup/joint/body name
% to its left-side counterpart (e.g. femur_r -> femur_l, walker_knee_r ->
% walker_knee_l) when applying right-leg-fitted coefficients to the left leg.
cfg.contralateralSuffix = struct('right', '_r', 'left', '_l');

% --- Joint -> relevant scale-column map --------------------------------------
% Used both to group muscles for the vectorized optimizer (Phase 1) and to
% decide which scale-factor columns are non-zero for each muscle's linear
% surrogate (Phase 4). A muscle's relevant columns = union of the columns for
% every joint it spans (from getJointsSpannedByMuscle_os4).
cfg.jointColumnMap = containers.Map( ...
    {'hip_r', 'walker_knee_r', 'patellofemoral_r', 'ankle_r', 'subtalar_r', 'mtp_r'}, ...
    { ...
      {'pelvis_X','pelvis_Y','pelvis_Z','femur_r'}, ...
      {'femur_r','tibia_r'}, ...
      {'femur_r','tibia_r'}, ...
      {'tibia_r','foot_r'}, ...
      {'tibia_r','foot_r'}, ...
      {'tibia_r','foot_r'} ...
    });

% Full ordered column layout every fitted coefficient row is zero-padded to.
cfg.scaleColumnOrder = {'pelvis_X','pelvis_Y','pelvis_Z','femur_r','tibia_r','foot_r'};

% --- Sampling ranges -----------------------------------------------------
% Every sample first draws ONE overall "model size" factor from
% cfg.modelSizeRange -- representing how big this particular (synthetic)
% person is overall, shared across every body segment in that sample, so a
% "large" sample scales pelvis/femur/tibia/foot together rather than
% independently -- then each body segment's FINAL scale factor is
% modelSize * (a value drawn from that segment's own cfg.ranges entry). So
% cfg.ranges below is now a RELATIVE range around the model-size factor, not
% an absolute scale-factor range: e.g. with modelSizeRange=[0.85 1.15] and
% pelvis_X range=[0.9 1.10], a sample with modelSize=0.92 gets a final
% pelvis_X of 0.92*[0.9 1.10] = [0.828 1.012], i.e. drawn from that interval.
% All 7 values (model size + 6 relative factors) are drawn from one joint
% Latin Hypercube (matlab/scaling/generateLHSSamples.m), so each is still
% evenly stratified over its own range.
%
% Flagged in the plan for the user to adjust if desired. Height/Mass are NOT
% sampled here -- they were only ever predictors for the MaxIso (strength)
% regression, which has been removed (Handsfield strength scaling is a fast
% closed-form calculation and never needed a surrogate; see
% matlab/deployment/optimisedModelMTU.m, which calls
% matlab/strength/scaleStrengthHandsfield.m directly with the caller's actual
% height/mass instead). ---
cfg.modelSizeRange = [0.85 1.15];

cfg.ranges = struct( ...
    'pelvis_X', [0.9 1.1], ...
    'pelvis_Y', [0.9 1.1], ...
    'pelvis_Z', [0.85 1.15], ...
    'femur_r',  [0.85 1.15], ...
    'tibia_r',  [0.95 1.15], ...
    'foot_r',   [0.95 1.15] ...
    );

% Order in which sampled columns are written to the sample log / discrete
% variable tables.
cfg.sampleColumnOrder = cfg.scaleColumnOrder;

% Per-coordinate joint range-of-motion overrides used by the optimizer's grid
% sampling (matlab/optimizer/groupMusclesByJoints.m), keyed by OpenSim
% Coordinate name, values in DEGREES (converted to radians internally, right
% before use, to match OpenSim's own units -- degrees here since that's what
% you actually think in when setting these), e.g. 'hip_flexion_r',
% 'knee_angle_r'. A coordinate not listed here uses the model's own <range>
% as before. Useful for narrowing to a realistic functional gait ROM (the
% model's full theoretical joint limits can include extreme end-range poses
% that are rarely physiologically meaningful and can degrade the optimizer's
% per-pose muscle-length solve) or widening a specific coordinate, without
% editing the .osim file. Empty by default (use every coordinate's own
% model-defined range). Example:
cfg.coordinateRangeOverridesDeg = containers.Map( ...
    {'hip_flexion_r','hip_adduction_r','hip_rotation_r','knee_angle_r', ...
     'ankle_angle_r', 'subtalar_angle_r'}, ...
    {[-30 100], [-30 20], [-20 20], [0 100], [-40 40], [-20 20]});

cfg.N               = 100;
cfg.rngSeed         = 42;
cfg.N_eval          = 12;      % matches original runLucasOptimizer.m default
cfg.keepIntermediateModels = false;  % override per-run if needed

% Caps the parfor pool runTrainingPipeline.m uses (matlab/runTrainingPipeline.m's
% setupWorkerPool helper). Each worker is a full separate MATLAB process
% (its own MATLAB+JVM baseline plus a broadcast copy of the reference cache
% plus fresh OpenSim Model loads per sample) -- peak memory scales roughly
% with worker count, wall-clock time roughly inversely. Leave [] to use
% whatever pool already exists or MATLAB's own default sizing (unchanged
% behaviour). Lower this (e.g. 4-8) if you're seeing memory pressure.
cfg.maxWorkers = [];

end
