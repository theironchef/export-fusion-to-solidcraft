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


def compare(expected_bodies, measure, rel_tol=1e-4):
    """Pairs Fusion's bodies with SolidCraft's by name, else by volume, and
    returns rows {name, fusion_mm3, solidcraft_mm3, ok}."""
    got = list((measure or {}).get("bodies", []))
    rows = []
    for body in expected_bodies:
        pick = next((g for g in got if g.get("name") == body["name"]), None)
        if pick is None and got:
            pick = min(got, key=lambda g: abs(g.get("volume_mm3", 0) - body["volume_mm3"]))
        if pick is not None:
            got.remove(pick)
        vol = pick.get("volume_mm3") if pick else None
        ok = vol is not None and abs(vol - body["volume_mm3"]) <= rel_tol * max(abs(body["volume_mm3"]), 1e-9)
        rows.append({"name": body["name"], "fusion_mm3": body["volume_mm3"], "solidcraft_mm3": vol, "ok": ok})
    for extra in got:
        rows.append({"name": extra.get("name"), "fusion_mm3": None,
                     "solidcraft_mm3": extra.get("volume_mm3"), "ok": False})
    return rows
