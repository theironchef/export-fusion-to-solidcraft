"""Replay an exported script with solidcraft-cli and compare the result with
what Fusion measured. No Fusion imports: runs from a shell too.

A sketch constraint or dimension that SolidCraft refuses (it already follows
from the others, say) is dropped and the script is run again, so one refused
relation does not lose the whole export. Any other failing step is reported.
"""

import json
import os
import re
import subprocess
import tempfile

STEP = re.compile(r"step (\d+) \(([\w.]+)\): (.*)", re.S)


def _run(cli, script, timeout):
    folder = tempfile.mkdtemp(prefix="f2s-")
    src = os.path.join(folder, "script.json")
    out = os.path.join(folder, "measure.json")
    with open(src, "w", encoding="utf-8") as f:
        json.dump(script, f)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run([cli, "eval", src, "--json-out", out, "--quiet"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=flags)
    measure = None
    if os.path.exists(out):
        try:
            with open(out, encoding="utf-8") as f:
                measure = json.load(f)
        except ValueError:
            measure = None
    return proc.returncode, proc.stderr or "", measure


def replay(cli, script, relation_steps, timeout=600, max_drops=200):
    """Returns {"script", "dropped", "error", "measure"}: the script that
    replays (relations SolidCraft refused removed), the removed steps, the
    first other failure if any, and the CLI's measurement."""
    commands = list(script["commands"])
    relations = set(relation_steps)
    # Track each command's place in the script as first written.
    origin = list(range(len(commands)))
    dropped = []
    while True:
        code, err, measure = _run(cli, {"commands": commands}, timeout)
        match = STEP.search(err)
        if code == 0 or not match:
            error = None if code == 0 else (err.strip()[:2000] or "solidcraft-cli exited with %d" % code)
            return {"script": {"commands": commands}, "dropped": dropped, "error": error, "measure": measure}
        index = int(match.group(1)) - 1  # the CLI counts steps from 1
        if index < 0 or index >= len(commands):
            return {"script": {"commands": commands}, "dropped": dropped,
                    "error": err.strip()[:2000], "measure": measure}
        if origin[index] not in relations or len(dropped) >= max_drops:
            return {"script": {"commands": commands}, "dropped": dropped,
                    "error": "step %d (%s): %s" % (index + 1, match.group(2), match.group(3).strip()[:1500]),
                    "measure": measure}
        dropped.append({"step": origin[index] + 1, "command": commands[index]["command"],
                        "params": commands[index]["params"], "error": match.group(3).strip()[:400]})
        del commands[index]
        del origin[index]


def _differences(body, pick, rel_tol):
    """What disagrees between Fusion's body and SolidCraft's: {} when they match."""
    out = {}
    vol = pick.get("volume_mm3")
    if vol is None or abs(vol - body["volume_mm3"]) > rel_tol * max(abs(body["volume_mm3"]), 1e-9):
        out["volume"] = True
    if body.get("area_mm2") and pick.get("area_mm2") is not None:
        if abs(pick["area_mm2"] - body["area_mm2"]) > rel_tol * body["area_mm2"]:
            out["area_mm2"] = [body["area_mm2"], pick["area_mm2"]]
    if body.get("center_mm") and pick.get("center_of_mass"):
        size = max(abs(body["volume_mm3"]), 1e-9) ** (1.0 / 3.0)
        off = max(abs(a - c) for a, c in zip(body["center_mm"], pick["center_of_mass"]))
        if off > rel_tol * max(size, 1.0):
            out["center_mm"] = [body["center_mm"], pick["center_of_mass"]]
    return out


def compare(expected_bodies, measure, rel_tol=1e-4):
    """Pairs each of Fusion's bodies with one of SolidCraft's and returns rows
    {name, fusion_mm3, solidcraft_mm3, ok, ...}. A body is ok when its volume
    agrees and, where Fusion's were recorded, its surface area and its centre
    of mass agree too: a chamfer or a part turn made the other way round keeps
    the volume and moves the centre.

    A pair is the body of the same name if that one matches, else any body
    that matches (the two programs number a pattern's copies differently; the
    row then carries solidcraft_name), else the same name or the nearest volume."""
    got = list((measure or {}).get("bodies", []))
    rows = []
    for body in expected_bodies:
        same = next((g for g in got if g.get("name") == body["name"]), None)
        pick = same if same is not None and not _differences(body, same, rel_tol) else None
        if pick is None:
            pick = next((g for g in got if not _differences(body, g, rel_tol)), None)
        if pick is None:
            pick = same
        if pick is None and got:
            pick = min(got, key=lambda g: abs(g.get("volume_mm3", 0) - body["volume_mm3"]))
        row = {"name": body["name"], "fusion_mm3": body["volume_mm3"],
               "solidcraft_mm3": pick.get("volume_mm3") if pick else None}
        if pick is None:
            row["ok"] = False
        else:
            got.remove(pick)
            diff = _differences(body, pick, rel_tol)
            row.update({k: v for k, v in diff.items() if k != "volume"})
            row["ok"] = not diff
            if pick.get("name") != body["name"]:
                row["solidcraft_name"] = pick.get("name")
        rows.append(row)
    for extra in got:
        rows.append({"name": extra.get("name"), "fusion_mm3": None,
                     "solidcraft_mm3": extra.get("volume_mm3"), "ok": False})
    return rows
