"""Turn a neutral model file (the add-in's .model.json) into a SolidCraft
script from a shell, and optionally replay it with solidcraft-cli.

    python tools/convert.py part.model.json part.json [--cli PATH] [--no-relations]
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "FusionToSolidCraft"))
from lib import emit, validate  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("out")
    ap.add_argument("--cli", help="path to solidcraft-cli, to replay and compare volumes")
    ap.add_argument("--no-relations", action="store_true", help="leave sketch constraints and dimensions out")
    args = ap.parse_args()
    with open(args.model, encoding="utf-8") as f:
        model = json.load(f)
    script, report = emit.emit(model, sketch_relations=not args.no_relations)
    status = 0
    if args.cli:
        result = validate.replay(args.cli, script, report["relation_steps"])
        script = result["script"]
        report["dropped"] = result["dropped"]
        report["error"] = result["error"]
        report["volumes"] = validate.compare(report["expected_bodies"], result["measure"])
        if result["error"] or not all(r["ok"] for r in report["volumes"]):
            status = 1
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(script, f, indent=1)
    with open(os.path.splitext(args.out)[0] + ".report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    print(json.dumps({k: report.get(k) for k in ("steps", "notes", "dropped", "error", "volumes")}, indent=1))
    return status


if __name__ == "__main__":
    sys.exit(main())
