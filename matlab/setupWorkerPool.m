function pool = setupWorkerPool(cfg)
% SETUPWORKERPOOL  Starts/resizes the parallel pool matlab/runTrainingPipeline.m
% uses to cfg.maxWorkers if set. Each parfor worker is a full separate
% MATLAB process (its own MATLAB+JVM baseline, plus a broadcast copy of the
% reference cache, plus fresh OpenSim Model loads per sample) -- peak memory
% scales roughly with worker count, wall-clock time roughly inversely.
% Leave cfg.maxWorkers unset (or []) to use whatever pool already exists or
% MATLAB's own default sizing -- unchanged behaviour from before this option
% existed. Reuses the existing pool as-is if it already has the requested
% size, rather than always tearing down and restarting.

existingPool = gcp('nocreate');
if ~isfield(cfg, 'maxWorkers') || isempty(cfg.maxWorkers)
    if isempty(existingPool)
        pool = parpool('local');
    else
        pool = existingPool;
    end
    return;
end

if ~isempty(existingPool) && existingPool.NumWorkers ~= cfg.maxWorkers
    delete(existingPool);
    existingPool = [];
end
if isempty(existingPool)
    pool = parpool('local', cfg.maxWorkers);
else
    pool = existingPool;
end

end
