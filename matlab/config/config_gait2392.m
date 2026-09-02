function cfg = config_gait2392()
% CONFIG_GAIT2392  gait2392 counterpart to config_Rajagopal2023.m -- drafted to
% demonstrate the pipeline generalizes to a second model, per your request,
% but NOT executed yet (Rajagopal2023 runs first). Everything in
% matlab/runTrainingPipeline.m, matlab/optimizer/*, matlab/fitting/* is unchanged;
% only this file differs from config_Rajagopal2023.m.
%
% Differences from Rajagopal2023 worth flagging before this is ever run:
% - gait2392 has no patella body/patellofemoral joint (Rajagopal's knee is
%   split into walker_knee_r + patellofemoral_r; gait2392's is a single
%   knee_r joint) -- so femur_r's scaleGroup here has no patella_r to lump in,
%   and jointColumnMap has no patellofemoral_r entry.
% - gait2392's Handsfield coefficient file (handsfieldRegressionCoefficients.xlsx)
%   has muscle names with stray literal quote characters embedded in the cell
%   text (e.g. "''glut_med1_r''") -- confirmed by direct inspection.
%   scaleStrengthHandsfield.m's cleanCoeffNames() strips these, so no change
%   needed there, but this is why exact-match lookups would otherwise fail.
% - gait2392 has torso muscles (ercspn_r/l, intobl_r/l, extobl_r/l) that also
%   end in '_r'/'_l' -- getLegMuscleNames.m's joint-based filter (not just
%   name suffix) is what correctly excludes these; a name-suffix-only filter
%   would not.
% - Muscle naming differs entirely from Rajagopal (e.g. glut_med1_r vs
%   glmed1_r, add_mag1/2/3_r vs addmagDist/Isch/Mid/Prox_r -- gait2392 has 3
%   adductor magnus segments where Rajagopal has 4) -- irrelevant to this
%   pipeline since nothing here hardcodes muscle names, but worth knowing if
%   spot-checking output against Rajagopal's.

projectRoot = fileparts(fileparts(fileparts(mfilename('fullpath'))));

cfg.modelName          = 'gait2392';
cfg.referenceModelPath = fullfile(projectRoot, 'models', 'gait2392.osim');
cfg.outputDir          = fullfile(projectRoot, 'Results', 'gait2392');
cfg.handsfieldCoeffFile = fullfile(projectRoot, 'handsfieldCoefficients', 'handsfieldRegressionCoefficients.xlsx');

cfg.muscleSuffix = '_r';

% See config_Rajagopal2023.m for what these do -- empty by default.
cfg.excludeMuscles = {};

% measureJoint/measureFrame: see config_Rajagopal2023.m -- same idea, but
% gait2392's knee joint is named 'knee_r' (a single joint), not
% 'walker_knee_r' + separate 'patellofemoral_r' as in Rajagopal2023.
cfg.scaleGroups = struct('name', {}, 'bodies', {}, 'axis', {}, 'measureJoint', {}, 'measureFrame', {});
cfg.scaleGroups(end+1) = struct('name','pelvis_X', 'bodies',{{'pelvis'}},                     'axis','X',   'measureJoint','hip_r',   'measureFrame','parent');
cfg.scaleGroups(end+1) = struct('name','pelvis_Y', 'bodies',{{'pelvis'}},                     'axis','Y',   'measureJoint','hip_r',   'measureFrame','parent');
cfg.scaleGroups(end+1) = struct('name','pelvis_Z', 'bodies',{{'pelvis'}},                     'axis','Z',   'measureJoint','hip_r',   'measureFrame','parent');
cfg.scaleGroups(end+1) = struct('name','femur_r',  'bodies',{{'femur_r'}},                    'axis','XYZ', 'measureJoint','knee_r',  'measureFrame','parent');
cfg.scaleGroups(end+1) = struct('name','tibia_r',  'bodies',{{'tibia_r'}},                    'axis','XYZ', 'measureJoint','ankle_r', 'measureFrame','parent');
cfg.scaleGroups(end+1) = struct('name','foot_r',   'bodies',{{'calcn_r','toes_r','talus_r'}}, 'axis','XYZ', 'measureJoint','mtp_r',   'measureFrame','parent');

cfg.contralateralSuffix = struct('right', '_r', 'left', '_l');

cfg.jointColumnMap = containers.Map( ...
    {'hip_r', 'knee_r', 'ankle_r', 'subtalar_r', 'mtp_r'}, ...
    { ...
      {'pelvis_X','pelvis_Y','pelvis_Z','femur_r'}, ...
      {'femur_r','tibia_r'}, ...
      {'tibia_r','foot_r'}, ...
      {'tibia_r','foot_r'}, ...
      {'tibia_r','foot_r'} ...
    });

cfg.scaleColumnOrder = {'pelvis_X','pelvis_Y','pelvis_Z','femur_r','tibia_r','foot_r'};

% Height/Mass are NOT sampled here -- see config_Rajagopal2023.m's comment:
% strength scaling is applied directly (matlab/strength/scaleStrengthHandsfield.m
% via matlab/deployment/optimisedModelMTU.m), not fit as a regression.
%
% cfg.ranges here is RELATIVE to cfg.modelSizeRange, not absolute -- see
% config_Rajagopal2023.m's comment for the full explanation. Final scale
% factor per body = modelSize * (value drawn from that body's cfg.ranges entry).
cfg.modelSizeRange = [0.85 1.15];

cfg.ranges = struct( ...
    'pelvis_X', [0.80 1.20], ...
    'pelvis_Y', [0.80 1.20], ...
    'pelvis_Z', [0.80 1.20], ...
    'femur_r',  [0.80 1.20], ...
    'tibia_r',  [0.80 1.20], ...
    'foot_r',   [0.80 1.20] ...
    );

cfg.sampleColumnOrder = cfg.scaleColumnOrder;

% See config_Rajagopal2023.m for what this does -- values in DEGREES, empty
% by default (use every coordinate's own model-defined range). gait2392's
% knee has only 'knee_r' (not 'walker_knee_r'/'knee_angle_r_beta' like
% Rajagopal2023).
cfg.coordinateRangeOverridesDeg = containers.Map('KeyType', 'char', 'ValueType', 'any');

cfg.N               = 100;
cfg.rngSeed         = 42;
cfg.N_eval          = 12;
cfg.keepIntermediateModels = false;

% See config_Rajagopal2023.m for what this does -- [] uses the existing/default
% pool sizing; lower it (e.g. 4-8) if you see memory pressure.
cfg.maxWorkers = [];

end
