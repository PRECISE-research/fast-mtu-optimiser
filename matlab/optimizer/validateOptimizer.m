function validateOptimizer(cfg, refCache, testModelPaths)
% VALIDATEOPTIMIZER  Runs both the original optim_algorithm\optimMuscleParams_os4.m
% (untouched baseline) and optimMuscleParams_cached.m on each model in
% testModelPaths, and reports per-muscle max absolute/relative differences in
% optimized OptimalFiberLength and TendonSlackLength, plus wall-clock time for
% each. refCache must already be built (buildReferenceCache.m) for the same
% cfg.referenceModelPath/N_eval as these test models were scaled from.

codeRoot = fileparts(fileparts(mfilename('fullpath'))); % matlab/optimizer/.. -> matlab/
addpath(fullfile(codeRoot, 'vendor', 'lucas_optimiser')); % optimMuscleParams_os4.m and its dependencies
import org.opensim.modeling.*

for k = 1:numel(testModelPaths)
    targPath = testModelPaths{k};
    fprintf('\n=== Test model %d/%d: %s ===\n', k, numel(testModelPaths), targPath);

    fprintf('Running ORIGINAL optimMuscleParams_os4...\n');
    tOrig = tic;
    logFolder = tempdir;
    [origModel, origInfo] = optimMuscleParams_os4(cfg.referenceModelPath, targPath, cfg.N_eval, logFolder);
    dtOrig = toc(tOrig);
    fprintf('Original took %.1fs\n', dtOrig);

    fprintf('Running CACHED optimMuscleParams_cached...\n');
    tCached = tic;
    [cachedModel, cachedInfo] = optimMuscleParams_cached(refCache, targPath); %#ok<ASGLU>
    dtCached = toc(tCached);
    fprintf('Cached took %.1fs\n', dtCached);

    origMuscles = origModel.getMuscles();
    cachedMuscles = cachedModel.getMuscles();

    nMus = numel(cachedInfo.colheader);
    maxAbsOFL = 0; maxRelOFL = 0; maxAbsTSL = 0; maxRelTSL = 0;
    worstMuscleOFL = ''; worstMuscleTSL = '';
    fprintf('%-14s %12s %12s %12s %12s\n', 'muscle', 'OFL_orig', 'OFL_cached', 'TSL_orig', 'TSL_cached');
    for i = 1:nMus
        name = cachedInfo.colheader{i};
        oOFL = origMuscles.get(name).getOptimalFiberLength();
        oTSL = origMuscles.get(name).getTendonSlackLength();
        cOFL = cachedMuscles.get(name).getOptimalFiberLength();
        cTSL = cachedMuscles.get(name).getTendonSlackLength();

        absOFL = abs(oOFL - cOFL); relOFL = absOFL / abs(oOFL);
        absTSL = abs(oTSL - cTSL); relTSL = absTSL / abs(oTSL);

        if relOFL > maxRelOFL, maxRelOFL = relOFL; worstMuscleOFL = name; end
        if relTSL > maxRelTSL, maxRelTSL = relTSL; worstMuscleTSL = name; end
        maxAbsOFL = max(maxAbsOFL, absOFL);
        maxAbsTSL = max(maxAbsTSL, absTSL);

        fprintf('%-14s %12.8f %12.8f %12.8f %12.8f\n', name, oOFL, cOFL, oTSL, cTSL);
    end

    fprintf('\n--- Comparison summary for %s ---\n', targPath);
    fprintf('Max abs OFL diff: %.3e m (muscle: %s, max rel: %.3e)\n', maxAbsOFL, worstMuscleOFL, maxRelOFL);
    fprintf('Max abs TSL diff: %.3e m (muscle: %s, max rel: %.3e)\n', maxAbsTSL, worstMuscleTSL, maxRelTSL);
    fprintf('Speedup this model (cached vs original, EXCLUDING one-time ref cache cost): %.1fx\n', dtOrig/dtCached);
    if maxRelOFL > 1e-4 || maxRelTSL > 1e-4
        warning('validateOptimizer:largeDiff', 'Relative difference exceeds 1e-4 -- investigate before proceeding.');
    else
        fprintf('PASS: all differences within numerical precision tolerance (<1e-4 relative).\n');
    end
end

end
