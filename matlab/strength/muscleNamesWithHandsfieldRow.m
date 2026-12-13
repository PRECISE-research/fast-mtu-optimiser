function names = muscleNamesWithHandsfieldRow(cfg, model)
% MUSCLENAMESWITHHANDSFIELDROW  The muscles deployment strength-scales.
%
% Every muscle in model that the Handsfield coefficient table
% (cfg.handsfieldCoeffFile) has a row for, in model order, as a row cell
% array. Strength scaling needs no fitted surrogate, so a muscle in
% cfg.excludeMuscles -- kept out of the optimiser and so out of the MTU
% coefficients -- is still covered. A muscle with no row (a torso muscle,
% say) keeps its force.
%
% Names are matched as scaleStrengthHandsfield.m matches them: exact string
% equality after trimming and stripping stray quote characters.

coeffTable = readtable(cfg.handsfieldCoeffFile, 'VariableNamingRule', 'preserve');
coeffNames = strtrim(string(coeffTable.MuscleNames));
coeffNames = erase(coeffNames, "'");
coeffNames = cellstr(erase(coeffNames, '"'));

muscles = model.getMuscles();
names = {};
for i = 0:muscles.getSize()-1
    name = char(muscles.get(i).getName());
    if ismember(name, coeffNames)
        names{end+1} = name; %#ok<AGROW>
    end
end

end
