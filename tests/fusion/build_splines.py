"""An open fit-point spline and a control-point spline, each closed by lines into a profile. Run inside Fusion."""
import adsk.core, adsk.fusion


def run(_):
    app = adsk.core.Application.get()
    app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    des = adsk.fusion.Design.cast(app.activeProduct)
    des.designType = adsk.fusion.DesignTypes.ParametricDesignType
    root = des.rootComponent
    P = adsk.core.Point3D.create
    F = root.features
    OP = adsk.fusion.FeatureOperations
    S = adsk.core.ValueInput.createByString

    sk = root.sketches.add(root.xYConstructionPlane); sk.name = "Wave"
    pts = adsk.core.ObjectCollection.create()
    for x, y in ((0, 3), (2, 4.5), (4, 2.5), (6, 4), (8, 3)):
        pts.add(P(x, y, 0))
    sp = sk.sketchCurves.sketchFittedSplines.add(pts)
    L = sk.sketchCurves.sketchLines
    a = L.addByTwoPoints(sp.endSketchPoint, P(8, 0, 0))
    b = L.addByTwoPoints(a.endSketchPoint, P(0, 0, 0))
    L.addByTwoPoints(b.endSketchPoint, sp.startSketchPoint)
    wave = F.extrudeFeatures.addSimple(sk.profiles.item(0), S("5 mm"), OP.NewBodyFeatureOperation).bodies.item(0)
    wave.name = "Wave"

    sk2 = root.sketches.add(root.xYConstructionPlane); sk2.name = "Hump"
    cps = [P(12, 0, 0), P(13, 4, 0), (P(15, 6, 0)), P(17, 1, 0), P(19, 5, 0), P(20, 0, 0)]
    cp = sk2.sketchCurves.sketchControlPointSplines.add(cps, adsk.fusion.SplineDegrees.SplineDegreeThree)
    sk2.sketchCurves.sketchLines.addByTwoPoints(cp.endSketchPoint, cp.startSketchPoint)
    prof = max(sk2.profiles, key=lambda p: p.areaProperties().area)
    hump = F.extrudeFeatures.addSimple(prof, S("5 mm"), OP.NewBodyFeatureOperation).bodies.item(0)
    hump.name = "Hump"
    print("built", des.timeline.count, "items;", [(b.name, round(b.volume * 1000.0, 4)) for b in root.bRepBodies])
