import adsk.core, adsk.fusion, math
def run(_):
    app = adsk.core.Application.get()
    app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    des = adsk.fusion.Design.cast(app.activeProduct)
    des.designType = adsk.fusion.DesignTypes.ParametricDesignType
    root = des.rootComponent
    VI = adsk.core.ValueInput; P = adsk.core.Point3D.create; F = root.features
    OP = adsk.fusion.FeatureOperations
    des.userParameters.add("WallT", VI.createByString("2 mm"), "mm", "")
    des.userParameters.add("BoxH", VI.createByString("20 mm"), "mm", "")
    # slot outline: two lines and two arcs, 60 x 30 overall (cm: centres at x=1.5 and 4.5, r 1.5)
    sk = root.sketches.add(root.xYConstructionPlane); sk.name = "Slot"
    C = sk.sketchCurves
    l1 = C.sketchLines.addByTwoPoints(P(1.5, 0, 0), P(4.5, 0, 0))
    a1 = C.sketchArcs.addByCenterStartSweep(P(4.5, 1.5, 0), l1.endSketchPoint, math.pi)
    l2 = C.sketchLines.addByTwoPoints(a1.endSketchPoint, P(1.5, 3, 0))
    a2 = C.sketchArcs.addByCenterStartSweep(P(1.5, 1.5, 0), l2.endSketchPoint, math.pi)
    sk.geometricConstraints.addCoincident(a2.endSketchPoint, l1.startSketchPoint) if a2.endSketchPoint != l1.startSketchPoint else None
    e1 = F.extrudeFeatures.addSimple(sk.profiles.item(0), VI.createByString("BoxH"), OP.NewBodyFeatureOperation)
    body = e1.bodies.item(0); body.name = "Tray"
    top = max(body.faces, key=lambda f: f.centroid.z)
    fc = adsk.core.ObjectCollection.create(); fc.add(top)
    si = F.shellFeatures.createInput(fc, False)
    si.insideThickness = VI.createByString("WallT")
    F.shellFeatures.add(si)
    # a small cut in the floor, patterned 3 x 1 along x, then mirrored... keep: rect pattern of a cut extrude
    sk2 = root.sketches.add(root.xYConstructionPlane); sk2.name = "Drain"
    sk2.sketchCurves.sketchCircles.addByCenterRadius(P(1.5, 1.0, 0), 0.2)
    prof = min(sk2.profiles, key=lambda p: p.areaProperties().area)
    e2 = F.extrudeFeatures.addSimple(prof, VI.createByString("WallT"), OP.CutFeatureOperation)
    oc = adsk.core.ObjectCollection.create(); oc.add(e2)
    ri = F.rectangularPatternFeatures.createInput(oc, root.xConstructionAxis, VI.createByString("4"), VI.createByString("10 mm"), adsk.fusion.PatternDistanceType.SpacingPatternDistanceType)
    ri.setDirectionTwo(root.yConstructionAxis, VI.createByString("1"), VI.createByString("0 mm"))
    rp = F.rectangularPatternFeatures.add(ri)
    # mirror the pattern across the plane y = 15 mm (offset construction plane)
    pi_ = root.constructionPlanes.createInput()
    pi_.setByOffset(root.xZConstructionPlane, VI.createByString("15 mm"))
    mid = root.constructionPlanes.add(pi_)
    mc = adsk.core.ObjectCollection.create(); mc.add(e2); mc.add(rp)
    mi = F.mirrorFeatures.createInput(mc, mid)
    F.mirrorFeatures.add(mi)
    # a second body (a bar across the tray) and a combine cut
    sk3 = root.sketches.add(root.xYConstructionPlane); sk3.name = "Bar"
    sk3.sketchCurves.sketchLines.addTwoPointRectangle(P(2.7, -0.5, 0), P(3.3, 3.5, 0))
    e3i = F.extrudeFeatures.createInput(sk3.profiles.item(0), OP.NewBodyFeatureOperation)
    e3i.setDistanceExtent(False, VI.createByString("12 mm"))
    e3i.startExtent = adsk.fusion.OffsetStartDefinition.create(VI.createByString("14 mm"))
    e3 = F.extrudeFeatures.add(e3i)
    bar = e3.bodies.item(0); bar.name = "Bar"
    tools = adsk.core.ObjectCollection.create(); tools.add(bar)
    ci = F.combineFeatures.createInput(body, tools)
    ci.operation = OP.CutFeatureOperation
    ci.isKeepToolBodies = False
    F.combineFeatures.add(ci)
    print("built", des.timeline.count, "items;", [(b.name, b.volume * 1000.0) for b in root.bRepBodies])
