# fusion-to-solidcraft

A Fusion add-in that exports a design's parametric history to SolidCraft.

It reads the open design's user parameters and timeline through Fusion's own
API and writes a SolidCraft command script (`.json`). Running that script in
SolidCraft rebuilds the part feature by feature, so the result has a timeline
and parameters you can change, not a dumb solid.

**Status: first version.** The script writer and the replay check are tested
against `solidcraft-cli` (0.57.0 nightly). The part that reads Fusion
(`lib/extract.py`) is written against Fusion's API documentation and has not
been run inside Fusion yet.

## What is exported

| Fusion | SolidCraft |
|---|---|
| User parameters, with their expressions | `parameters.add` |
| Sketches: lines, circles, arcs, ellipses, fit-point splines, points, construction geometry | `sketch.*`, on the same plane |
| Sketch constraints: horizontal, vertical, parallel, perpendicular, tangent, equal, concentric, coincident, midpoint, collinear, symmetry | `sketch.constraint.*` |
| Sketch dimensions: linear, offset, diameter, radius, angle | `sketch.dimension` |
| Extrude (distance, two sides, symmetric, through all, taper, start offset) | `solid.extrude` |
| Revolve by an angle | `solid.revolve` |
| Fillet (constant radius), chamfer | `solid.fillet`, `solid.chamfer` |
| Shell | `solid.shell` |
| Combine | `solid.combine` |
| Mirror, circular and rectangular pattern (of bodies or features) | `solid.mirror`, `solid.pattern.*` |
| Hole (simple, counterbore, countersink) | `solid.hole` |

A value keeps its expression when the expression only uses user parameters
(`T`, `L / 2 - 10 mm`). A value whose expression names one of Fusion's own
model parameters (`d12 * 2`) is exported as the number.

Everything else is listed in the report file and left out: sweep, loft,
thread, draft, sheet metal, surfaces, To Object extents, variable fillets,
elliptical arcs, conics, control-point splines, extrudes of a face. Features
after a left-out one may then fail.

## Known limits

- Sketch planes are exported where they are. A sketch on an offset plane or
  on a face does not follow that plane or face when a parameter moves it.
- Fillet, chamfer and shell picks are points on the edges and faces, as
  SolidCraft's script commands take them.
- A component that is moved or turned is exported where it was modelled.
- Part-turn revolves and patterns, and rectangular pattern directions, may
  run the other way: the report asks you to check them.

## Install

1. Copy the `FusionToSolidCraft` folder into Fusion's add-ins folder:
   - Windows: `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns`
   - Mac: `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns`
2. In Fusion: Utilities > Add-Ins > Scripts and Add-Ins, pick
   **FusionToSolidCraft** and run it.
3. A button **Export to SolidCraft** appears in Utilities > Add-Ins.

## Use

Open a design, press **Export to SolidCraft**, choose where to save.

- **Sketch constraints and dimensions**: off writes the sketch geometry only.
- **Also save what was read**: writes `<name>.model.json`, the add-in's own
  reading of the design. Attach it to a bug report.
- **solidcraft-cli**: the full path to `solidcraft-cli`. When given, the
  script is replayed after the export, a sketch constraint or dimension that
  SolidCraft refuses is dropped, and each body's volume is compared with
  Fusion's. The result is shown and written to the report.

Files written: `<name>.json` (the script) and `<name>.report.json`.

Open the result in SolidCraft:

```
solidcraft-cli run part.json --save part.sc
solidcraft-cli eval part.json
```

## From a shell

`tools/convert.py` turns a saved `.model.json` into a script without Fusion:

```
python tools/convert.py part.model.json part.json --cli path/to/solidcraft-cli
```

## Tests

```
python tests/test_emit.py
```

Set `SOLIDCRAFT_CLI` to also replay the test model and compare its volume.

## Layout

- `FusionToSolidCraft/lib/extract.py`: Fusion design to a neutral model (mm, degrees). The only file that needs Fusion.
- `FusionToSolidCraft/lib/emit.py`: neutral model to a SolidCraft script.
- `FusionToSolidCraft/lib/validate.py`: replay with `solidcraft-cli` and compare volumes.
