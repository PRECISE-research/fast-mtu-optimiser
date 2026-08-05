function runTrainingPipeline(cfg, mode)
% RUNTRAININGPIPELINE  Config-driven orchestrator: generate LHS samples, then
% for each one -- scale -> optimize (cached) -> extract -- in parallel via
% parfor, writing one small CSV row per sample plus a
% sampleLog.csv (always kept, regardless of cfg.keepIntermediateModels, so any
% sample can be regenerated deterministically later). This is the "repeat the
% process for any future model" entry point: only cfg changes per model
% (see matlab/config/config_Rajagopal2023.m and config_gait2392.m); this file
% doesn't reference Rajagopal- or gait2392-specific names anywhere.
%
%   mode = 'resume' (default if omitted) -- only generates SampleIDs whose
%     discreteVariables/sample_<id>.csv doesn't already exist (e.g. an
%     earlier run only finished 31 of 100 samples: this generates just the
%     other 69). matlab/determineSamplesToProcess.m also checks each existing
%     sample's recorded scale factors against what cfg would produce for
%     that SampleID right now, and regenerates (with a warning) any that
%     don't match -- guards against silently mixing samples from an earlier
%     run whose cfg.N/rngSeed/ranges/modelSizeRange has since changed.
%   mode = 'recreate' -- ignores whatever's on disk and (re)generates every
%     sample, overwriting existing files. Use this if you've deliberately
%     changed the config and want a clean, fully consistent dataset.
% If every sample already exists and is consistent, this returns immediately
% without building the reference cache or starting a parallel pool.
%
% Fitting (matlab/fitting/fitLinearSurrogates.m) is a separate, later step --
% kept decoupled so a partially-completed or interrupted run's data can still
% be loaded and fit without rerunning the (expensive) sampling.
%
% MEMORY: each parfor worker is a SEPARATE MATLAB process (its own MATLAB+JVM
% baseline, typically several hundred MB to ~1GB before this code does
% anything), plus its own copy of refCache (broadcast once when the parfor
% block starts) plus two fresh org.opensim.modeling.Model loads per sample
% (the generic model reloaded for scaling in scaleModelManual.m, and the
% just-scaled model reloaded in optimMuscleParams_cached.m) -- Model objects
% are Java/JNI-backed, so they don't always get reclaimed as promptly as
% plain MATLAB arrays. Total peak memory scales roughly with the number of
% concurrent workers. If cfg.maxWorkers is set, the pool is capped/resized to
% that many workers before sampling starts (leave unset/empty to use
% whatever pool/default MATLAB would normally pick -- unchanged behaviour).
% Each iteration also explicitly reassigns its Model-holding variable to []
% before finishing, to encourage prompter Java-side reclamation within a
% long-lived worker rather than relying solely on end-of-iteration scope exit
% (parfor disallows clear() of named variables in the loop body -- a
% "Transparency violation" -- so [] reassignment is used instead).

if nargin < 2 || isempty(mode)
    mode = 'resume';
end

projectRoot = fileparts(fileparts(mfilename('fullpath')));
codeRoot = fullfile(projectRoot, 'matlab'); % includes matlab/vendor/lucas_optimiser via genpath below
addpath(projectRoot);
addpath(genpath(codeRoot));

if ~isfolder(cfg.outputDir), mkdir(cfg.outputDir); end
discreteVarDir = fullfile(cfg.outputDir, 'discreteVariables');
if ~isfolder(discreteVarDir), mkdir(discreteVarDir); end
modelsDir = fullfile(cfg.outputDir, 'models');
if cfg.keepIntermediateModels && ~isfolder(modelsDir), mkdir(modelsDir); end

T = generateLHSSamples(cfg);
writetable(T, fullfile(cfg.outputDir, 'sampleLog.csv'));
fprintf('Wrote sampleLog.csv (%d samples, seed=%d).\n', height(T), cfg.rngSeed);

[sampleIdsToProcess, resumedCount, staleCount] = determineSamplesToProcess(cfg, T, mode);
nSamples = height(T);
fprintf('Mode: %s. %d/%d samples already done and kept, %d flagged stale/mismatched, %d to generate now.\n', ...
    mode, resumedCount, nSamples, staleCount, numel(sampleIdsToProcess));

success = false(nSamples, 1);
errMsgs = cell(nSamples, 1);
sampleTime = zeros(nSamples, 1);
success(setdiff(T.SampleID, sampleIdsToProcess)) = true; % already-verified resumed samples

if isempty(sampleIdsToProcess)
    fprintf('Nothing to do -- every sample already exists and matches the current config.\n');
    return;
end

fprintf('Building reference cache (one-time cost for this whole run)...\n');
refCacheT0 = tic;
refCache = buildReferenceCache(cfg);
fprintf('Reference cache built in %.1f min.\n', toc(refCacheT0)/60);

import org.opensim.modeling.*
refModelForNaming = Model(cfg.referenceModelPath);
refModelForNaming.initSystem();
muscleNames = getLegMuscleNames(cfg, refModelForNaming);
clear refModelForNaming

pool = setupWorkerPool(cfg);
fprintf('Running %d samples across %d workers.\n', numel(sampleIdsToProcess), pool.NumWorkers);

% parfor's loop variable must be a contiguous increasing range -- it can't
% take sampleIdsToProcess directly (that's generally non-contiguous once
% some samples are already done, e.g. [2 4 6 8 9 10] with 1,3,5,7 resumed).
% So the loop runs over the contiguous k=1:nToProcess instead, looking up the
% real sample ID inside, and writes into nToProcess-sized temporary arrays
% (parfor also can't classify success(sampleIdsToProcess(k)) as a valid
% sliced write -- only success(k), a direct function of the loop variable,
% is accepted) -- those get scattered back into the full N-sized
% success/errMsgs/sampleTime arrays afterwards, in ordinary serial code.
nToProcess = numel(sampleIdsToProcess);
successTemp = false(nToProcess, 1);
errMsgsTemp = cell(nToProcess, 1);
sampleTimeTemp = zeros(nToProcess, 1);

parfor k = 1:nToProcess
    addpath(projectRoot); %#ok<*PFPS>
    addpath(genpath(codeRoot));
    import org.opensim.modeling.*

    i = sampleIdsToProcess(k); %#ok<PFBNS>
    sampleRow = T(i,:); %#ok<PFBNS>
    sampleId = sampleRow.SampleID;
    tStart = tic;
    try
        tmpModelPath = fullfile(tempdir, sprintf('%s_scaled_%d.osim', cfg.modelName, sampleId));
        scaleModelManual(cfg, sampleRow, tmpModelPath);

        [optModel, ~] = optimMuscleParams_cached(refCache, tmpModelPath);

        outRow = extractMuscleParams(refCache, optModel, muscleNames);
        fullRow = [sampleRow, outRow];
        writetable(fullRow, fullfile(discreteVarDir, sprintf('sample_%d.csv', sampleId)));

        if cfg.keepIntermediateModels
            copyfile(tmpModelPath, fullfile(modelsDir, sprintf('%s_scaled_%d.osim', cfg.modelName, sampleId)));
            optModel.print(fullfile(modelsDir, sprintf('%s_opt_%d.osim', cfg.modelName, sampleId)));
        end
        if isfile(tmpModelPath)
            delete(tmpModelPath);
        end

        successTemp(k) = true;
    catch ME
        successTemp(k) = false;
        errMsgsTemp{k} = ME.message;
        fprintf('Sample %d FAILED: %s\n', sampleId, ME.message);
    end
    optModel = []; %#ok<NASGU> % release Java-backed handle before next iteration on this worker
    sampleTimeTemp(k) = toc(tStart);
end

success(sampleIdsToProcess) = successTemp;
sampleTime(sampleIdsToProcess) = sampleTimeTemp;
errMsgs(sampleIdsToProcess) = errMsgsTemp;

fprintf('\n=== runTrainingPipeline complete: %d/%d samples succeeded (overall) ===\n', sum(success), nSamples);
fprintf('Mean per-sample time this run (within worker): %.1f min\n', mean(sampleTimeTemp)/60);
if any(~success)
    failedIds = T.SampleID(~success);
    fprintf('Failed sample IDs: %s\n', mat2str(failedIds'));
    for i = find(~success)'
        fprintf('  sample %d: %s\n', T.SampleID(i), errMsgs{i});
    end
end

end
