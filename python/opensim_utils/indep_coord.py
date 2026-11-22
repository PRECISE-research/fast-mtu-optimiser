"""Reimplementation of matlab/vendor/lucas_optimiser/getIndipCoordAndJoint.m
(Modenese et al. 2015, Apache 2.0 -- see package docstring)."""
from __future__ import annotations

import opensim as osim


def get_indep_coord_and_joint(osim_model: "osim.Model", constraint_coord_name: str) -> tuple[str, str]:
    """Given a dependent coordinate's name, finds the independent coordinate
    and joint driving it via a CoordinateCouplerConstraint (the mechanism
    OpenSim's Rajagopal/gait2392-family models use for e.g. the patella).
    """
    state = osim_model.initSystem()
    constraint_coord = osim_model.getCoordinateSet().get(constraint_coord_name)

    if not constraint_coord.isConstrained(state):
        raise ValueError(f"{constraint_coord_name} is not a constrained coordinate.")

    constraint_set = osim_model.getConstraintSet()
    for i in range(constraint_set.getSize()):
        curr_constr = constraint_set.get(i)
        casted = osim.CoordinateCouplerConstraint.safeDownCast(curr_constr)
        if casted is None:
            continue

        dep_coord_name = casted.getDependentCoordinateName()
        if dep_coord_name.startswith(constraint_coord_name):
            ind_names = casted.getIndependentCoordinateNames()
            if ind_names.getSize() == 1:
                ind_coord_name = ind_names.get(0)
                ind_coord_joint_name = (
                    osim_model.getCoordinateSet().get(ind_coord_name).getJoint().getName())
                return ind_coord_name, ind_coord_joint_name
            elif ind_names.getSize() > 1:
                raise ValueError(
                    "get_indep_coord_and_joint: the CoordinateCouplerConstraint has "
                    "more than one independent coordinate; not supported.")

    raise ValueError(f"No CoordinateCouplerConstraint found for {constraint_coord_name}.")
