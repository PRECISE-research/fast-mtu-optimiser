function T = generateLHSSamples(cfg)
% GENERATELHSSAMPLES  Draw cfg.N samples via one joint Latin Hypercube over
% cfg.modelSizeRange plus every column in cfg.sampleColumnOrder (the 6 body
% scale factors), mapped to cfg.ranges. Each sample's final per-body scale
% factor = modelSize * (relative value drawn from that body's cfg.ranges
% entry) -- so all body segments in one sample scale together with an
% overall "how big is this person" factor, with cfg.ranges controlling how
% much each segment is allowed to vary relative to that. See
% config_Rajagopal2023.m's cfg.ranges comment for the full explanation and a
% worked example. If cfg.modelSizeRange is not present, defaults to [1 1]
% (modelSize always 1, i.e. cfg.ranges behaves as an absolute range exactly
% as before).
%
% Returns a table with columns SampleID, ModelSize, <cfg.sampleColumnOrder>
% (the final, already-multiplied scale factors -- this is what
% scaleModelManual.m and everything downstream consumes). ModelSize is kept
% only for traceability/logging, not used as a regression predictor.
% Reproducible via a fixed RNG seed (cfg.rngSeed).

if isfield(cfg, 'modelSizeRange')
    modelSizeRange = cfg.modelSizeRange;
else
    modelSizeRange = [1 1];
end

relativeCols = cfg.sampleColumnOrder;
nRelative = numel(relativeCols);
allCols = [{'ModelSize'}, relativeCols];
nCols = nRelative + 1;

rngState = rng(cfg.rngSeed, 'twister');
unitSamples = lhsdesign(cfg.N, nCols); % N-by-nCols, each column ~ uniform(0,1), stratified
rng(rngState); % restore caller's RNG state

rawData = zeros(cfg.N, nCols);
rawData(:,1) = modelSizeRange(1) + unitSamples(:,1) * (modelSizeRange(2) - modelSizeRange(1));
for c = 1:nRelative
    r = cfg.ranges.(relativeCols{c});
    rawData(:,c+1) = r(1) + unitSamples(:,c+1) * (r(2) - r(1));
end

modelSize = rawData(:,1);
relativeFactors = rawData(:,2:end);
finalScaleFactors = relativeFactors .* modelSize; % Nx(nRelative), modelSize broadcast across columns

T = array2table([modelSize, finalScaleFactors], 'VariableNames', allCols);
T = addvars(T, (1:cfg.N)', 'Before', 1, 'NewVariableNames', 'SampleID');

end
