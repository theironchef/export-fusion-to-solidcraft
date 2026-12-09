# export-fusion-to-solidcraft

A Fusion add-in that exports a design's parametric history to SolidCraft.

It reads the open design's user parameters and timeline through Fusion's own
API and writes a SolidCraft command script (`.json`). Running that script in
SolidCraft rebuilds the part feature by feature, so the result has a timeline
and parameters you can change, not a dumb solid.

**Status: first version, not yet run inside Fusion.** Read the table below
before relying on it: it says, function by function, what has been tested and
how.

## What works and what does not

There are three stages, and they are not equally proven:

1. **Reading the design in Fusion** (`lib/extract.py`). Written against
   Fusion's API documentation. **It has not been run inside Fusion yet**, so
   every row below is unproven at this stage until someone exports a real
   design.
2. **Writing the SolidCraft script** (`lib/emit.py`).
3. **Replaying the script** with `solidcraft-cli` and comparing each body's
   volume with Fusion's (`lib/validate.py`).

Stages 2 and 3 are covered by `tests/test_emit.py` on one fixture design (a
plate with a filleted edge and a circular pattern of holes cut by an extrude).
The tests pass against `solidcraft-cli` 0.59.0.

| Fusion | SolidCraft | Script writer | Replayed in SolidCraft |
|---|---|---|---|
| User parameters, with their expressions | `parameters.add` | tested | tested |
| Sketch lines, on a base plane and on an offset plane | `sketch.*` | tested | tested |
| Sketch circles | `sketch.*` | tested | tested |
| Sketch constraints (horizontal, vertical, parallel, perpendicular, tangent, equal, concentric, coincident, midpoint, collinear, symmetry) | `sketch.constraint.*` | tested for horizontal and vertical only | tested for those two; a constraint SolidCraft refuses is dropped and reported |
| Sketch dimensions (linear, offset, diameter, radius, angle) | `sketch.dimension` | tested for linear and diameter | tested |
| Extrude by a distance, new body and cut | `solid.extrude` | tested | tested, volume matches |
| Fillet, constant radius | `solid.fillet` | tested | tested, volume matches |
| Circular pattern | `solid.pattern.*` | tested | tested, volume matches |
| A feature that is not supported is named in the report | report | tested | not applicable |
| Sketch arcs, ellipses, fit-point splines, points, construction geometry | `sketch.*` | written, **not tested** | **not tested** |
| Extrude: two sides, symmetric, through all, taper, start offset | `solid.extrude` | written, **not tested** | **not tested** |
| Revolve by an angle | `solid.revolve` | written, **not tested** | **not tested** |
| Chamfer | `solid.chamfer` | written, **not tested** | **not tested** |
| Shell | `solid.shell` | written, **not tested** | **not tested** |
| Combine | `solid.combine` | written, **not tested** | **not tested** |
| Mirror, rectangular pattern | `solid.mirror`, `solid.pattern.*` | written, **not tested** | **not tested** |
| Hole (simple, counterbore, countersink) | `solid.hole` | written, **not tested** | **not tested** |

"Written, not tested" means the code exists and no test or real design has
exercised it. Expect mistakes there.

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
