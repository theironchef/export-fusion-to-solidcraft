"""Patterns and mirrors of bodies, and a two-direction pattern of a feature. Run inside Fusion."""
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
    X = F.extrudeFeatures

    sk = root.sketches.add(root.xYConstructionPlane); sk.name = "Plate"
    sk.sketchCurves.sketchLines.addTwoPointRectangle(P(0, 0, 0), P(10, 6, 0))
    plate = X.addSimple(sk.profiles.item(0), S("5 mm"), OP.NewBodyFeatureOperation).bodies.item(0)
    plate.name = "Plate"

    # a pocket cut, patterned 3 x 2 (spacing 25 mm in x, 20 mm in y)
    sk2 = root.sketches.add(root.xYConstructionPlane); sk2.name = "Pocket"
    sk2.sketchCurves.sketchLines.addTwoPointRectangle(P(1, 1, 0), P(2.5, 2, 0))
    i = X.createInput(sk2.profiles.item(0), OP.CutFeatureOperation)
    i.setDistanceExtent(False, S("2 mm"))
    i.startExtent = adsk.fusion.OffsetStartDefinition.create(S("3 mm"))
    cut = X.add(i)
    oc = adsk.core.ObjectCollection.create(); oc.add(cut)
    ri = F.rectangularPatternFeatures.createInput(oc, root.xConstructionAxis, S("3"), S("25 mm"),
                                                  adsk.fusion.PatternDistanceType.SpacingPatternDistanceType)
    ri.setDirectionTwo(root.yConstructionAxis, S("2"), S("20 mm"))
    F.rectangularPatternFeatures.add(ri)

    # a peg body off to the side, patterned as a body 2 x 2 by extent (30 mm in x, 20 mm in y overall)
    sk3 = root.sketches.add(root.xYConstructionPlane); sk3.name = "Peg"
    sk3.sketchCurves.sketchCircles.addByCenterRadius(P(13, 1, 0), 0.4)
    peg = X.addSimple(sk3.profiles.item(0), S("12 mm"), OP.NewBodyFeatureOperation).bodies.item(0)
    peg.name = "Peg"
    oc = adsk.core.ObjectCollection.create(); oc.add(peg)
    ri = F.rectangularPatternFeatures.createInput(oc, root.xConstructionAxis, S("2"), S("30 mm"),
                                                  adsk.fusion.PatternDistanceType.ExtentPatternDistanceType)
    ri.setDirectionTwo(root.yConstructionAxis, S("2"), S("20 mm"))
    F.rectangularPatternFeatures.add(ri)

    # a fin body, mirrored as a body about the YZ plane, and patterned as a body about Z (5 copies in 180 deg)
    sk4 = root.sketches.add(root.xYConstructionPlane); sk4.name = "Fin"
    sk4.sketchCurves.sketchLines.addTwoPointRectangle(P(20, -0.2, 0), P(23, 0.2, 0))
    fin = X.addSimple(sk4.profiles.item(0), S("7 mm"), OP.NewBodyFeatureOperation).bodies.item(0)
    fin.name = "Fin"
    oc = adsk.core.ObjectCollection.create(); oc.add(fin)
    ci = F.circularPatternFeatures.createInput(oc, root.zConstructionAxis)
    ci.quantity = S("5"); ci.totalAngle = S("180 deg"); ci.isSymmetric = False
    F.circularPatternFeatures.add(ci)
    oc = adsk.core.ObjectCollection.create(); oc.add(root.bRepBodies.itemByName("Plate"))
    mi = F.mirrorFeatures.createInput(oc, root.xZConstructionPlane)
    F.mirrorFeatures.add(mi)
    print("built", des.timeline.count, "items;", [(b.name, round(b.volume * 1000.0, 4)) for b in root.bRepBodies])
