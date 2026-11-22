function [sampleIdsToProcess, resumedCount, staleCount] = determineSamplesToProcess(cfg, T, mode)
% DETERMINESAMPLESTOPROCESS  Given the full LHS sample table T (from
% generateLHSSamples.m) and a mode, returns which SampleIDs still need
% scale->optimize->extract run.
%
% mode = 'recreate': every SampleID in T (ignores whatever's on disk --
%   existing Results/<model>/discreteVariables/sample_<id>.csv files get
%   overwritten as each sample is reprocessed).
% mode = 'resume': SampleIDs whose sample_<id>.csv does NOT already exist, OR
%   exists but its recorded scale-factor columns don't match what T says for
%   that SampleID right now -- guards against silently mixing samples from an
%   earlier run with a different cfg.N/cfg.rngSeed/cfg.ranges/cfg.modelSizeRange
%   (generateLHSSamples.m is deterministic for a given cfg, so a mismatch
%   here means the config changed since that file was written). A mismatched
%   sample is warned about and re-added to the to-do list rather than
%   silently kept or silently blocking the whole resume.
%
% resumedCount/staleCount are diagnostic counts (already-consistent samples
% skipped / existing-but-mismatched samples flagged for regeneration) for the
% caller to report.

if strcmp(mode, 'recreate')
    sampleIdsToProcess = T.SampleID;
    resumedCount = 0;
    staleCount = 0;
    return;
end

if ~strcmp(mode, 'resume')
    error('determineSamplesToProcess:badMode', 'mode must be ''resume'' or ''recreate'', got ''%s''.', mode);
end

discreteVarDir = fullfile(cfg.outputDir, 'discreteVariables');

toProcess = zeros(0,1);
resumedCount = 0;
staleCount = 0;
for i = 1:height(T)
    sampleId = T.SampleID(i);
    existingFile = fullfile(discreteVarDir, sprintf('sample_%d.csv', sampleId));
    if ~isfile(existingFile)
        toProcess(end+1,1) = sampleId; %#ok<AGROW>
        continue;
    end

    existingRow = readtable(existingFile);
    consistent = true;
    for c = 1:numel(cfg.scaleColumnOrder)
        col = cfg.scaleColumnOrder{c};
        if ~ismember(col, existingRow.Properties.VariableNames) || abs(existingRow.(col)(1) - T.(col)(i)) > 1e-9
            consistent = false;
            break;
        end
    end

    if consistent
        resumedCount = resumedCount + 1;
    else
        warning('determineSamplesToProcess:staleSample', ...
            ['Sample %d exists but its recorded scale factors don''t match the ' ...
             'current config (cfg.N/rngSeed/ranges/modelSizeRange may have changed ' ...
             'since it was generated) -- regenerating it.'], sampleId);
        toProcess(end+1,1) = sampleId; %#ok<AGROW>
        staleCount = staleCount + 1;
    end
end

sampleIdsToProcess = toProcess;

end
