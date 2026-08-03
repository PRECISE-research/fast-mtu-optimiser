function scaleFactors = inferScaleFactors(scaledModel, refModel, cfg)
% INFERSCALEFACTORS  Recovers per-body scale factors from an already-scaled
% OpenSim model by comparing joint-offset geometry against the unscaled
% refModel, since OpenSim does not persist "this body was scaled by X" as a
% queryable property after scaling -- this works regardless of what process
% produced scaledModel (this project's own scaleModelManual.m, standard
% marker-based ScaleTool scaling, or anything else), as long as it's a
% geometrically-scaled variant of the same generic model.
%
% For each cfg.scaleGroups(i), measures the offset of the group's
% measureJoint's measureFrame-side frame from its own body's origin (a
% PhysicalOffsetFrame's position resolved into its body's own frame via
% findTransformInBaseFrame -- a fixed model-definition property, not
% pose-dependent, so no State is needed), in both scaledModel and refModel.
% The ratio (per-axis for the anisotropic pelvis groups, vector norm for the
% isotropic femur/tibia/foot groups) is the recovered scale factor.
%
% Also computes the mirrored left-side factor for every right-side group
% (name ending in cfg.contralateralSuffix.right) by substituting
% cfg.contralateralSuffix.left into the group's joint/body names, since
% scaledModel's left and right sides need not share the same scale factor.
%
% Returns a struct with one field per right-side cfg.scaleColumnOrder entry
% (e.g. pelvis_X, femur_r, tibia_r, foot_r) plus mirrored left-side fields
% (femur_l, tibia_l, foot_l).

scaledModel.initSystem();
refModel.initSystem();

scaleFactors = struct();

for i = 1:numel(cfg.scaleGroups)
    grp = cfg.scaleGroups(i);
    scaleFactors.(grp.name) = measureGroupScale(scaledModel, refModel, grp);

    if endsWith(grp.name, cfg.contralateralSuffix.right)
        leftGrp = grp;
        leftGrp.name = strrep(grp.name, cfg.contralateralSuffix.right, cfg.contralateralSuffix.left);
        leftGrp.measureJoint = mirrorSideName(grp.measureJoint, cfg);
        leftGrp.bodies = cellfun(@(b) mirrorSideName(b, cfg), grp.bodies, 'UniformOutput', false);
        scaleFactors.(leftGrp.name) = measureGroupScale(scaledModel, refModel, leftGrp);
    end
end

end

function name = mirrorSideName(name, cfg)
if endsWith(name, cfg.contralateralSuffix.right)
    name = strrep(name, cfg.contralateralSuffix.right, cfg.contralateralSuffix.left);
end
end

function ratio = measureGroupScale(scaledModel, refModel, grp)
jointS = scaledModel.getJointSet().get(grp.measureJoint);
jointR = refModel.getJointSet().get(grp.measureJoint);

switch grp.measureFrame
    case 'parent'
        pS = jointS.getParentFrame().findTransformInBaseFrame().p();
        pR = jointR.getParentFrame().findTransformInBaseFrame().p();
    case 'child'
        pS = jointS.getChildFrame().findTransformInBaseFrame().p();
        pR = jointR.getChildFrame().findTransformInBaseFrame().p();
    otherwise
        error('inferScaleFactors:badFrame', 'measureFrame must be ''parent'' or ''child'', got %s', grp.measureFrame);
end
vS = [pS.get(0), pS.get(1), pS.get(2)];
vR = [pR.get(0), pR.get(1), pR.get(2)];

switch grp.axis
    case 'X', ratio = vS(1) / vR(1);
    case 'Y', ratio = vS(2) / vR(2);
    case 'Z', ratio = vS(3) / vR(3);
    otherwise % 'XYZ', isotropic
        ratio = norm(vS) / norm(vR);
end
end
