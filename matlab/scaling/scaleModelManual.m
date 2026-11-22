function scaledModel = scaleModelManual(cfg, sampleRow, outPath)
% SCALEMODELMANUAL  Apply manual (non-marker-based) anisotropic/isotropic body
% scaling to cfg.referenceModelPath per cfg.scaleGroups, using sample values in
% sampleRow (a 1-row table containing every cfg.scaleColumnOrder column, e.g.
% one row of generateLHSSamples' output). Returns the scaled org.opensim.modeling.Model
% (already initSystem'd) and, if outPath is given, writes it to disk.
%
% Uses the OpenSim MATLAB API (ScaleTool/ModelScaler/Scale) directly rather than
% writing an XML setup file and shelling out to opensim-cmd.exe -- confirmed
% working against RajagopalLaiUhlrich2023.osim (verified both mass-preservation
% and that geometry actually changes: a 1.3x isotropic femur_r scale moved
% glmax1_r's length from 0.1915 m to 0.2112 m). preserve_mass_distribution is
% kept true: this pipeline only cares about geometric scaling here -- muscle
% strength is applied separately (matlab/strength/scaleStrengthHandsfield.m).
%
% IMPORTANT: exactly one Scale object is built per unique body, with all of
% that body's cfg.scaleGroups contributions merged into one Vec3 first. The
% pelvis is split across three scaleGroups (pelvis_X/Y/Z, one axis each) --
% ModelScaler.processModel does NOT combine multiple separate Scale objects
% that target the same segment name; it silently keeps only the last one
% added and drops the rest. An earlier version created one Scale object per
% (scaleGroup, body) pair, which for the pelvis meant three Scale objects all
% named 'pelvis' -- only the Z-axis one (added last) actually took effect,
% leaving pelvis_X/pelvis_Y silently stuck at 1.0 in every model this pipeline
% ever scaled, regardless of the sampled value. Confirmed by direct
% measurement: requesting (pelvis_X,pelvis_Y,pelvis_Z) = (1.10, 0.90, 1.05)
% actually produced (1.00, 1.00, 1.05) in the resulting geometry.

import org.opensim.modeling.*

if nargin < 3
    outPath = '';
end

model = Model(cfg.referenceModelPath);
model.initSystem();

modelScaler = ScaleTool().getModelScaler();
modelScaler.setApply(true);
modelScaler.setPreserveMassDist(true);
order = ArrayStr();
order.append('manualScale');
modelScaler.setScalingOrder(order);

bodyScaleVec = containers.Map('KeyType', 'char', 'ValueType', 'any');
for i = 1:numel(cfg.scaleGroups)
    grp = cfg.scaleGroups(i);
    val = sampleRow.(grp.name);

    for b = 1:numel(grp.bodies)
        bodyName = grp.bodies{b};
        if isKey(bodyScaleVec, bodyName)
            v = bodyScaleVec(bodyName);
        else
            v = [1 1 1];
        end
        switch grp.axis
            case 'X', v(1) = val;
            case 'Y', v(2) = val;
            case 'Z', v(3) = val;
            otherwise, v = [val val val]; % 'XYZ' isotropic -- this body has only this one contributing group
        end
        bodyScaleVec(bodyName) = v;
    end
end

scaleSet = modelScaler.getScaleSet();
bodyNames = keys(bodyScaleVec);
for i = 1:numel(bodyNames)
    v = bodyScaleVec(bodyNames{i});
    sc = Scale();
    sc.setSegmentName(bodyNames{i});
    sc.setScaleFactors(Vec3(v(1), v(2), v(3)));
    sc.setApply(true);
    scaleSet.cloneAndAppend(sc);
end

ok = modelScaler.processModel(model, '', -1);
if ~ok
    error('scaleModelManual:processModelFailed', 'ModelScaler.processModel returned false for sample %d.', sampleRow.SampleID);
end

if ~isempty(outPath)
    outDir = fileparts(outPath);
    if ~isempty(outDir) && ~isfolder(outDir)
        mkdir(outDir);
    end
    model.print(outPath);
end

scaledModel = model;

end
