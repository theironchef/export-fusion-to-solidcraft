"""Run with: python tests/test_emit.py
Set SOLIDCRAFT_CLI to the path of solidcraft-cli to also replay the scripts."""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "FusionToSolidCraft"))
from lib import emit, validate  # noqa: E402


def load():
    with open(os.path.join(HERE, "fixtures", "plate.model.json"), encoding="utf-8") as f:
        return json.load(f)


def test_script_shape():
    script, report = emit.emit(load())
    cmds = script["commands"]
    ids = [c["command"] for c in cmds]
    assert ids[:5] == ["parameters.add"] * 5
    assert cmds[5] == {"command": "sketch.create", "params": {"plane": "XY", "name": "Sketch1"}}
    extrude = next(c for c in cmds if c["command"] == "solid.extrude")["params"]
    assert extrude["distance"] == "T" and extrude["profiles"] == [{"curves": ["l1", "l2", "l3", "l4"]}]
    assert extrude["body_name"] == "Plate"
    second = [c for c in cmds if c["command"] == "sketch.create"][1]["params"]
    assert second == {"plane": "XY", "offset": 6.0, "name": "Sketch2"}
    # "d7 * 2" names a model parameter the script does not define: the number is used.
    dims = [c["params"] for c in cmds if c["command"] == "sketch.dimension"]
    assert dims[-1]["value"] == 4.0 and dims[0]["value"] == "L"
    assert any(n["feature"] == "Thread1" for n in report["notes"])
    for i in report["relation_steps"]:
        assert cmds[i]["command"].startswith(("sketch.constraint.", "sketch.dimension"))


def test_no_relations():
    script, report = emit.emit(load(), sketch_relations=False)
    assert report["relation_steps"] == []
    assert not any(c["command"].startswith("sketch.constraint.") for c in script["commands"])


def test_replay():
    cli = os.environ.get("SOLIDCRAFT_CLI")
    if not cli:
        print("  (SOLIDCRAFT_CLI not set: replay skipped)")
        return
    model = load()
    script, report = emit.emit(model)
    result = validate.replay(cli, script, report["relation_steps"])
    assert result["error"] is None and result["dropped"] == [], result
    rows = validate.compare(report["expected_bodies"], result["measure"])
    assert all(r["ok"] for r in rows), rows

    # A constraint SolidCraft refuses is dropped and the rest still replays.
    bad = copy.deepcopy(model)
    bad["timeline"][0]["constraints"].append({"kind": "vertical", "line": "line:0"})
    script, report = emit.emit(bad)
    result = validate.replay(cli, script, report["relation_steps"])
    assert result["error"] is None, result["error"]
    assert len(result["dropped"]) == 1 and result["dropped"][0]["command"] == "sketch.constraint.vertical"
    assert all(r["ok"] for r in validate.compare(report["expected_bodies"], result["measure"]))


def test_replay_fusion_exports():
    """Models that lib/extract.py read out of designs built in Fusion (tests/fusion/build_*.py)."""
    cli = os.environ.get("SOLIDCRAFT_CLI")
    if not cli:
        print("  (SOLIDCRAFT_CLI not set: replay skipped)")
        return
    # A part turn is noted for the reader to check; these fixtures carry Fusion's centre of mass,
    # so compare() has checked it.
    for name in ("fusion-plate", "fusion-flange", "fusion-tray", "fusion-extrudes", "fusion-holes",
                 "fusion-copies", "fusion-sketch", "fusion-splines"):
        with open(os.path.join(HERE, "fixtures", name + ".model.json"), encoding="utf-8") as f:
            model = json.load(f)
        script, report = emit.emit(model)
        assert all("part" in n["note"] and "turn" in n["note"] for n in report["notes"]), (name, report["notes"])
        result = validate.replay(cli, script, report["relation_steps"])
        assert result["error"] is None and result["dropped"] == [], (name, result)
        rows = validate.compare(report["expected_bodies"], result["measure"])
        assert rows and all(r["ok"] for r in rows), (name, rows)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
