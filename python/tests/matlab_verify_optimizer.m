% Cross-check 3 helper (MATLAB side): scales models/RajagopalLaiUhlrich2023.osim
% with a handful of hand-picked scale-factor rows via
% matlab/scaling/scaleModelManual.m + matlab/optimizer/optimMuscleParams_cached.m,
% and dumps per-muscle OptimalFiberLength/TendonSlackLength to CSV for
% python/tests/verify_optimizer_against_matlab.py to diff against the Python
% scaling/scale_model_manual.py + optimizer/optim_muscle_params_cached.py
% output on the identical rows.

% Project root is resolved from this script's location (python/tests/), so it
% works wherever the repo is cloned. Set MTU_PROJECT_ROOT to override.
projectRoot = getenv('MTU_PROJECT_ROOT');
if isempty(projectRoot)
    projectRoot = fileparts(fileparts(fileparts(mfilename('fullpath'))));
end
codeRoot = fullfile(projectRoot, 'matlab');
addpath(projectRoot);
addpath(genpath(codeRoot));

cfg = config_Rajagopal2023();

outDir = fullfile(projectRoot, 'python', 'tests', '_verify_optimizer');
if ~isfolder(outDir), mkdir(outDir); end

% Trimmed to 1 row (was 3): a long-running single MATLAB -batch process
% doing repeated buildReferenceCache/scaleModelManual/optimMuscleParams_cached
% calls back-to-back was observed to crash MATLAB's JVM (Fatal Java
% Exception, abort() inside osimJavaJNI.dll) after ~20-30 min of sustained
% OpenSim JNI calls in a single session -- an environment/resource issue in
% MATLAB's OpenSim Java bindings under prolonged load, not something this
% verification script can work around other than doing less work per
% session (which is also why the real pipeline uses parfor workers rather
% than one long-lived process -- see runTrainingPipeline.m's header comment
% on JNI-backed handle accumulation).
rows = struct( ...
    'SampleID', {1}, ...
    'pelvis_X', {1.10}, ...
    'pelvis_Y', {0.95}, ...
    'pelvis_Z', {1.05}, ...
    'femur_r',  {1.15}, ...
    'tibia_r',  {1.05}, ...
    'foot_r',   {0.97});

refCache = buildReferenceCache(cfg);

for i = 1:numel(rows)
    sampleRow = struct2table(rows(i));
    tmpModelPath = fullfile(outDir, sprintf('matlab_scaled_%d.osim', i));
    scaleModelManual(cfg, sampleRow, tmpModelPath);

    [optModel, simInfo] = optimMuscleParams_cached(refCache, tmpModelPath);

    muscleNames = simInfo.colheader';
    OFL = simInfo.LmOptLts_opt(1,:)';
    TSL = simInfo.LmOptLts_opt(2,:)';
    T = table(muscleNames, OFL, TSL);
    writetable(T, fullfile(outDir, sprintf('matlab_result_%d.csv', i)));
end

fprintf('MATLAB_OPTIMIZER_VERIFY_DONE\n');
