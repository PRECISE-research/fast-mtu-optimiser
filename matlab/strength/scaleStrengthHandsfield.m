function [model, muscleInfo] = scaleStrengthHandsfield(cfg, model, height, mass, muscleNames)
% SCALESTRENGTHHANDSFIELD  Handsfield et al. (2014) muscle-volume-based strength
% scaling, adapted from scaleStrengthHandsfiedReg_EM.m with three changes:
%
% 1. The Handsfield coefficient file is taken from cfg.handsfieldCoeffFile
%    instead of being hardcoded to "...Raja.xlsx" -- the original _EM script
%    hardcodes that filename even along the code path intended for gait2392,
%    which would silently apply the wrong model's regression coefficients.
% 2. Muscle names are matched by exact string equality after trimming
%    whitespace/stray quote characters, rather than substring `contains`.
%    (handsfieldRegressionCoefficients.xlsx for gait2392 has names wrapped in
%    literal extra quote characters, e.g. "''glut_med1_r''" -- the trim
%    handles this.)
% 3. Takes the muscle list to process as an explicit muscleNames argument
%    instead of deriving it internally (it used to always call
%    getLegMuscleNames(cfg, model), i.e. right leg only) -- so callers control
%    scope. matlab/deployment/optimisedModelMTU.m passes BOTH legs' muscle
%    names in one call: recalculateMuscleVolumes_EM.m's multi-segment
%    redistribution (addmag/glmax/glmed/glmin/edl/ehl/per...) already
%    disambiguates sides by each name's last character, exactly like the
%    original (pre-generalization) Handsfield scripts, which likewise always
%    processed every muscle in the model in one call.
%
% model must already be loaded + initSystem()'d (typically the model just
% returned by optimMuscleParams_cached, so strength is scaled using the
% *optimized* OptimalFiberLength, per this project's scale -> optimize ->
% strength-scale ordering). Mutates model's MaxIsometricForce in place for
% every muscle in muscleNames and returns it, plus the per-muscle muscleInfo
% struct (volumes/forces) for inspection/logging.
%
% Reuses recalculateMuscleVolumes_EM.m unchanged for the multi-segment
% proportional volume redistribution.

coeffTable = readtable(cfg.handsfieldCoeffFile, 'VariableNamingRule', 'preserve');
coeffNames = cleanCoeffNames(string(coeffTable.MuscleNames));
b1all = coeffTable.b1;
b2all = coeffTable.b2;

muscles = model.getMuscles();

muscleInfo = struct();
for i = 1:numel(muscleNames)
    name = muscleNames{i};
    mus = muscles.get(name);

    muscleInfo(i).muscleNames = name;
    muscleInfo(i).muscleOptFiberLength = mus.getOptimalFiberLength() * 100; % m -> cm, Handsfield convention
    muscleInfo(i).specificTension = 55; % N/cm^2, O'Brien et al. 2010
    muscleInfo(i).muscleForce = mus.getMaxIsometricForce();
    muscleInfo(i).presentVolume = (muscleInfo(i).muscleForce * muscleInfo(i).muscleOptFiberLength) / muscleInfo(i).specificTension;

    match = find(strcmp(coeffNames, name));
    if isempty(match)
        error('scaleStrengthHandsfield:noCoeff', ...
            'No Handsfield coefficient row found for muscle "%s" in %s', name, cfg.handsfieldCoeffFile);
    end
    muscleInfo(i).b1 = b1all(match(1));
    muscleInfo(i).b2 = b2all(match(1));
end

totalVolume = (47 * mass * height) + 1285; % Handsfield 2014, fig 5A; single lower limb

muscleInfo = recalculateMuscleVolumes_EM(muscleInfo, totalVolume);

for i = 1:numel(muscleInfo)
    updatedForce = (muscleInfo(i).specificTension * muscleInfo(i).updatedVolume) / muscleInfo(i).muscleOptFiberLength;
    muscleInfo(i).updatedMuscleForce = updatedForce;
    muscles.get(muscleInfo(i).muscleNames).setMaxIsometricForce(updatedForce);
end

end

function cleaned = cleanCoeffNames(rawNames)
cleaned = strtrim(rawNames);
cleaned = erase(cleaned, "'");
cleaned = erase(cleaned, '"');
end
