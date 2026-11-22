"""Port of matlab/strength/recalculateMuscleVolumes_EM.m.

Re-derived from the already cross-language-verified
minimalDeployment/python/optimise_model_mtu.py's
``_recalculate_muscle_volumes_portable`` (same multi-segment volume
redistribution special-casing: addmag/edl+ehl/per/gemelli/obt_internus) --
adapted here to the full pipeline's dict-list muscle_info convention. Do NOT
"simplify" this: the exact string-matching quirks are load-bearing for
muscles whose Handsfield-fitted names don't line up cleanly with the
model's own per-segment naming.
"""
from __future__ import annotations

import re


def recalculate_muscle_volumes(muscle_info: list[dict], total_volume: float) -> list[dict]:
    names = [m["muscleNames"] for m in muscle_info]

    def is_multiseg(name: str) -> bool:
        return any(ch.isdigit() for ch in name) or any(
            tag in name for tag in ("addmag", "edl", "ehl", "per", "gemelli"))

    def contains_side(substr: str, side_char: str) -> list[int]:
        return [j for j, n in enumerate(names) if substr in n and n[-1] == side_char]

    for ii, info in enumerate(muscle_info):
        if info["b1"] != 0 and info["b2"] != 0:
            info["updatedVolume"] = (info["b1"] * total_volume) + info["b2"]

            if is_multiseg(names[ii]):
                mcheck = re.sub(r"\d+", "", names[ii])
                side_char = mcheck[-1]
                iseg = contains_side(mcheck[:-2], side_char)

                if len(iseg) == 1:
                    if "addmag" in mcheck:
                        iseg = contains_side("addmag", side_char)
                    elif "edl" in mcheck or "ehl" in mcheck:
                        iseg = [j for j, n in enumerate(names)
                                if ("edl" in n or "ehl" in n) and n[-1] == side_char]
                    elif "per" in mcheck:
                        iseg = contains_side("per", side_char)
                    elif "gemelli" in mcheck:
                        iseg = contains_side("gemelli", side_char)

                tot_present_vol = sum(muscle_info[k]["presentVolume"] for k in iseg)

                if "gemelli" in mcheck:
                    info["updatedVolume"] = info["updatedVolume"] * (1 / 3)
                elif "obt_internus" in mcheck:
                    iseg = contains_side("gemelli", side_char)
                    volume_gemelli = (muscle_info[iseg[0]]["b1"] * total_volume) + muscle_info[iseg[0]]["b2"]
                    info["updatedVolume"] = (info["updatedVolume"] + volume_gemelli / 3) * (1 / 3)
                else:
                    info["updatedVolume"] = info["updatedVolume"] * info["presentVolume"] / tot_present_vol
        else:
            info["updatedVolume"] = info["presentVolume"]

    return muscle_info
