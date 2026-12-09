# export-fusion-to-solidcraft

A Fusion add-in that exports a design's parametric history to SolidCraft.

It reads the open design's user parameters and timeline through Fusion's own
API and writes a SolidCraft command script (`.json`). Running that script in
SolidCraft rebuilds the part feature by feature, so the result has a timeline
and parameters you can change, not a dumb solid.

**Status: first version.** It has exported three small designs out of Fusion
and each replays in SolidCraft with the same volume. It has not been tried on
a real, hand-made design, and the add-in's own button and dialog have not been
clicked: the runs below called the same code through Fusion's script server.

## What works and what does not

There are three stages:

1. **Reading the design in Fusion** (`lib/extract.py`).
2. **Writing the SolidCraft script** (`lib/emit.py`).
3. **Replaying the script** with `solidcraft-cli` and comparing each body's
   volume with Fusion's (`lib/validate.py`).

"Proven" below means all three stages ran on a design built in Fusion 2707.1.23
(`tests/fusion/build_*.py`) and SolidCraft 0.59.0 rebuilt every body to
Fusion's volume within 1e-9 relative. What Fusion's reader produced is kept in
`tests/fixtures/fusion-*.model.json`, so stages 2 and 3 are retested by
`tests/test_emit.py` without Fusion.

| Fusion | SolidCraft | State |
|---|---|---|
| User parameters, with their expressions | `parameters.add` | proven |
| Sketch lines, circles and arcs, on a base plane and on a body's face | `sketch.*` | proven |
| Constraints: horizontal, vertical, coincident | `sketch.constraint.*` | proven |
| Dimensions: horizontal and vertical distance, diameter | `sketch.dimension` | proven |
| Extrude by a distance: new body, cut, through all, from an offset start | `solid.extrude` | proven |
| Revolve, full turn | `solid.revolve` | proven |
| Fillet, constant radius | `solid.fillet` | proven |
| Chamfer, equal distance | `solid.chamfer` | proven |
| Shell, one face removed, inside thickness | `solid.shell` | proven |
| Hole, simple, through all | `solid.hole` | proven |
| Circular pattern of a feature | `solid.pattern.*` | proven |
| Rectangular pattern of a feature, one direction | `solid.pattern.*` | proven |
| Mirror of features about an offset construction plane | `solid.mirror` | proven |
| Combine, cut, tool body removed | `solid.combine` | proven |
| A feature that is not supported is named in the report | report | tested with a made-up model only |
| Constraints: parallel, perpendicular, tangent, equal, concentric, midpoint, collinear, symmetry | `sketch.constraint.*` | written, **never run** |
| Dimensions: offset, radius, angle | `sketch.dimension` | written, **never run** |
| Sketch ellipses, fit-point splines, points, construction geometry | `sketch.*` | written, **never run** |
| Extrude: two sides, symmetric, taper | `solid.extrude` | written, **never run** |
| Revolve by a part turn | `solid.revolve` | written, **never run** |
| Chamfer with two distances or distance and angle | `solid.chamfer` | written, **never run** |
| Combine join and intersect; keeping the tool body | `solid.combine` | written, **never run** |
| Hole to a depth, counterbore, countersink | `solid.hole` | written, **never run** |
| Patterns and mirrors of bodies; two-direction patterns | `solid.pattern.*`, `solid.mirror` | written, **never run** |
| The add-in's button, dialog and file writing (`FusionToSolidCraft.py`) | | written, **never run** |

"Written, never run" means the code exists and nothing has exercised it.
Expect mistakes there: the first run in Fusion found one (a through-all hole
was reported as unsupported), now fixed.

### Changing a parameter after export

The script keeps `PlateLen` as a parameter, but fillet, chamfer and shell
picks are fixed points. Tried on the plate: setting `PlateLen` from 80 mm to
100 mm makes SolidCraft refuse the fillet, because its pick points stay where
the corner edges were. Sketches and extrudes follow the parameter; picked edges and faces do
not.

### Not exported

These are named in the report file and left out. Features after a left-out one
may then fail.

- Sweep, loft, thread, draft
- Sheet metal, surfaces
- To Object extents, extrudes of a face
- Variable-radius fillets
- Elliptical arcs, conics, control-point splines
- Assemblies and joints: a component that is moved or turned is exported where
  it was modelled

### Values and expressions

A value keeps its expression when the expression only uses user parameters
(`T`, `L / 2 - 10 mm`). A value whose expression names one of Fusion's own
model parameters (`d12 * 2`) is exported as the number.

### Rerunning the Fusion check

With Fusion running and its local script server on, run each
`tests/fusion/build_*.py` in Fusion, then `lib/extract.py`'s `extract(design)`
on the active design, and save the result as JSON. `tools/convert.py` turns
that file into a script and replays it.

## Known limits

- Sketch planes are exported where they are. A sketch on an offset plane or
  on a face does not follow that plane or face when a parameter moves it.
- Fillet, chamfer and shell picks are points on the edges and faces, as
  SolidCraft's script commands take them.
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

## License

Apache License 2.0. See [LICENSE](LICENSE).
