"""Fusion add-in: Export to SolidCraft.

Adds a button to Utilities > Add-Ins. It reads the open design's parameters
and timeline and writes a SolidCraft command script (.json) that rebuilds the
part feature by feature, with a report of what was left out. When the path to
solidcraft-cli is given, the script is replayed there and each body's volume
is compared with Fusion's.
"""

import json
import os
import traceback

import adsk.core
import adsk.fusion

from .lib import emit, extract, validate

CMD_ID = "f2s_export_to_solidcraft"
PANEL_ID = "SolidScriptsAddinsPanel"
SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")

_handlers = []


def _settings():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_settings(values):
    try:
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(values, f, indent=1)
    except Exception:
        pass


class Created(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            cmd = args.command
            saved = _settings()
            inputs = cmd.commandInputs
            inputs.addBoolValueInput("relations", "Sketch constraints and dimensions", True, "",
                                     saved.get("relations", True))
            inputs.addBoolValueInput("model", "Also save what was read (.model.json)", True, "",
                                     saved.get("model", False))
            inputs.addStringValueInput("cli", "solidcraft-cli (optional)", saved.get("cli", ""))
            inputs.addTextBoxCommandInput(
                "help", "", "With the path to solidcraft-cli, the script is replayed after the export "
                "and each body's volume is compared with Fusion's.", 3, True)
            on_execute = Execute()
            cmd.execute.add(on_execute)
            _handlers.append(on_execute)
        except Exception:
            adsk.core.Application.get().userInterface.messageBox(traceback.format_exc())


class Execute(adsk.core.CommandEventHandler):
    def notify(self, args):
        app = adsk.core.Application.get()
        ui = app.userInterface
        try:
            inputs = args.command.commandInputs
            options = {"relations": inputs.itemById("relations").value,
                       "model": inputs.itemById("model").value,
                       "cli": inputs.itemById("cli").value.strip().strip('"')}
            _save_settings(options)
            design = adsk.fusion.Design.cast(app.activeProduct)
            if design is None:
                ui.messageBox("Open a design first.")
                return
            if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
                ui.messageBox("This design has no timeline (direct modelling), so there is no history to export.")
                return
            dialog = ui.createFileDialog()
            dialog.title = "Export to SolidCraft"
            dialog.filter = "SolidCraft command script (*.json)"
            dialog.initialFilename = design.parentDocument.name + ".json"
            if dialog.showSave() != adsk.core.DialogResults.DialogOK:
                return
            path = dialog.filename
            base = os.path.splitext(path)[0]

            model = extract.extract(design)
            script, report = emit.emit(model, sketch_relations=options["relations"])
            lines = ["%d steps written." % report["steps"]]
            if options["cli"]:
                if os.path.isfile(options["cli"]):
                    result = validate.replay(options["cli"], script, report["relation_steps"])
                    script = result["script"]
                    report["dropped"] = result["dropped"]
                    report["error"] = result["error"]
                    report["volumes"] = validate.compare(report["expected_bodies"], result["measure"])
                    if result["error"]:
                        lines.append("SolidCraft stopped: " + result["error"][:400])
                    else:
                        good = sum(1 for r in report["volumes"] if r["ok"])
                        lines.append("Replayed in SolidCraft: %d of %d bodies match Fusion's volume."
                                     % (good, len(report["volumes"])))
                    if result["dropped"]:
                        lines.append("%d sketch constraints or dimensions SolidCraft refused were left out."
                                     % len(result["dropped"]))
                else:
                    lines.append("solidcraft-cli was not found at that path, so the script was not replayed.")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(script, f, indent=1)
            with open(base + ".report.json", "w", encoding="utf-8") as f:
                json.dump(report, f, indent=1)
            if options["model"]:
                with open(base + ".model.json", "w", encoding="utf-8") as f:
                    json.dump(model, f, indent=1)
            if report["notes"]:
                lines.append("")
                lines.append("%d items need a look (all are in the report file):" % len(report["notes"]))
                for note in report["notes"][:12]:
                    lines.append("  %s: %s" % (note["feature"], note["note"]))
            for warning in report.get("warnings", [])[:6]:
                lines.append("  " + warning)
            ui.messageBox("\n".join(lines), "Export to SolidCraft")
        except Exception:
            ui.messageBox("Export to SolidCraft failed:\n" + traceback.format_exc())


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        definition = ui.commandDefinitions.itemById(CMD_ID)
        if definition is None:
            definition = ui.commandDefinitions.addButtonDefinition(
                CMD_ID, "Export to SolidCraft",
                "Writes the design's parameters and timeline as a SolidCraft command script.")
        on_created = Created()
        definition.commandCreated.add(on_created)
        _handlers.append(on_created)
        panel = ui.allToolbarPanels.itemById(PANEL_ID)
        if panel is not None and panel.controls.itemById(CMD_ID) is None:
            panel.controls.addCommand(definition)
    except Exception:
        if ui:
            ui.messageBox("Export to SolidCraft could not start:\n" + traceback.format_exc())


def stop(context):
    try:
        ui = adsk.core.Application.get().userInterface
        panel = ui.allToolbarPanels.itemById(PANEL_ID)
        if panel is not None:
            control = panel.controls.itemById(CMD_ID)
            if control is not None:
                control.deleteMe()
        definition = ui.commandDefinitions.itemById(CMD_ID)
        if definition is not None:
            definition.deleteMe()
    except Exception:
        pass
