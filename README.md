# export-fusion-to-solidcraft

A Fusion add-in that exports a design's parametric history to SolidCraft.

It reads the open design's user parameters and timeline through Fusion's own
API and writes a SolidCraft command script (`.json`). Running that script in
SolidCraft rebuilds the part feature by feature, so the result has a timeline
and parameters you can change, not a dumb solid.

**Status: first version.** It has exported eight small made-up designs out of
Fusion, and SolidCraft rebuilds every body of each to Fusion's volume, surface
area and centre of mass. It has not been tried on a real, hand-made design.

## Pictures

Each row is one test design: on the left Fusion's own view of what it built,
on the right SolidCraft's picture of the part it rebuilt from the exported
script (`solidcraft-cli snapshot`). Every body in these matches Fusion's
volume, surface area and centre of mass.

| | Fusion | SolidCraft, from the exported script |
|---|---|---|
| Tray: arcs, shell, pattern, mirror, combine cut | ![Tray in Fusion](docs/img/tray-fusion.png) | ![Tray rebuilt in SolidCraft](docs/img/tray-solidcraft.png) |
| Holes, chamfers and a quarter-turn revolve | ![Holes in Fusion](docs/img/holes-fusion.png) | ![Holes rebuilt in SolidCraft](docs/img/holes-solidcraft.png) |
| Constrained sketch, ellipse and closed spline | ![Sketch design in Fusion](docs/img/sketch-fusion.png) | ![Sketch design rebuilt in SolidCraft](docs/img/sketch-solidcraft.png) |
| Patterns and mirrors of features and bodies | ![Copies in Fusion](docs/img/copies-fusion.png) | ![Copies rebuilt in SolidCraft](docs/img/copies-solidcraft.png) |

## What works and what does not

There are three stages:

1. **Reading the design in Fusion** (`lib/extract.py`).
2. **Writing the SolidCraft script** (`lib/emit.py`).
3. **Replaying the script** with `solidcraft-cli` and comparing each body
   with Fusion's (`lib/validate.py`): volume, surface area and centre of mass,
   each within 1e-4 relative. The centre catches a chamfer, a part turn or a
   pattern made the other way round, which keeps the volume.

"Proven" below means all three stages ran on a design built in Fusion 2707.1.23
(`tests/fusion/build_*.py`) and SolidCraft 0.59.0 rebuilt every body to match.
What Fusion's reader produced is kept in `tests/fixtures/fusion-*.model.json`,
so stages 2 and 3 are retested by `tests/test_emit.py` without Fusion.

| Fusion | SolidCraft | State |
|---|---|---|
| User parameters, with their expressions | `parameters.add` | proven |
| Sketch lines, circles, arcs, ellipses, points and construction geometry, on a base plane and on a body's face | `sketch.*` | proven |
| Fit-point and control-point splines, open and closed, as their exact curve | `sketch.spline.control_knots` | proven |
| Constraints: horizontal, vertical, coincident, parallel, perpendicular, tangent, equal, concentric, midpoint, collinear, symmetry | `sketch.constraint.*` | proven |
| Dimensions: horizontal and vertical distance, offset, diameter, radius, angle | `sketch.dimension` | proven |
| Extrude by a distance: new body, cut, through all, two sides, symmetric, taper, from an offset start | `solid.extrude` | proven |
| Revolve: full turn about a base axis, part turn about a sketch line | `solid.revolve` | proven |
| Fillet, constant radius | `solid.fillet` | proven |
| Chamfer: equal distance, two distances, distance and angle | `solid.chamfer` | proven |
| Shell, one face removed, inside thickness | `solid.shell` | proven |
| Hole: simple, counterbore, countersink; to a depth with a tip angle, and through all | `solid.hole` | proven |
| Circular pattern of a feature and of a body, full and part turn | `solid.pattern.*` | proven |
| Rectangular pattern of a feature and of a body, one and two directions, by spacing and by extent | `solid.pattern.*` | proven |
| Mirror of features and of a body | `solid.mirror` | proven |
| Combine: join, cut, intersect; tool body removed or kept | `solid.combine` | proven |
| The add-in loads in Fusion, its button is on Utilities > Add-Ins and its dialog opens | | proven |
| The dialog's OK, the file-save step and the result message (`FusionToSolidCraft.py`) | | written, **never run** |
| A feature that is not supported is named in the report | report | tested with a made-up model only |

Each "proven" row is proven for the one or two cases its test design holds,
not for every variation: a fillet on a spline edge or a hole on a slanted face
has not been tried.

What the runs in Fusion found and fixed:

- A through-all hole was reported as unsupported.
- A closed fit-point spline came out 0.65% off in volume, because the two
  programs fit a curve through points differently. Splines are now exported as
  their exact curve (control points and knots), so they match; in SolidCraft
  they are then control-point splines, not fit-point ones.
- The two programs number a pattern's copies differently, so the check now
  pairs bodies by shape, not by name.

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
- Elliptical arcs, conics, fixed splines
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
