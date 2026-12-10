"""Holes to a depth, counterbore and countersink; chamfers with two distances and with distance and angle;
a part-turn revolve about a sketch line. Run inside Fusion."""
import math
import adsk.core, adsk.fusion


def run(_):
    app = adsk.core.Application.get()
    app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    des = adsk.fusion.Design.cast(app.activeProduct)
    des.designType = adsk.fusion.DesignTypes.ParametricDesignType
    root = des.rootComponent
    VI = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    F = root.features
    OP = adsk.fusion.FeatureOperations
    S = VI.createByString

    sk = root.sketches.add(root.xYConstructionPlane); sk.name = "Block"
    sk.sketchCurves.sketchLines.addTwoPointRectangle(P(0, 0, 0), P(8, 4, 0))
    body = F.extrudeFeatures.addSimple(sk.profiles.item(0), S("20 mm"), OP.NewBodyFeatureOperation).bodies.item(0)
    body.name = "Block"
    top = max(body.faces, key=lambda f: f.centroid.z)
    H = F.holeFeatures

    h = H.createSimpleInput(S("6 mm"))
    h.setPositionByPoint(top, P(1.5, 2, 2)); h.setDistanceExtent(S("12 mm")); h.tipAngle = S("118 deg")
    H.add(h)
    h = H.createCounterboreInput(S("5 mm"), S("9 mm"), S("4 mm"))
    h.setPositionByPoint(top, P(4, 2, 2)); h.setDistanceExtent(S("15 mm")); h.tipAngle = S("180 deg")
    H.add(h)
    h = H.createCountersinkInput(S("4 mm"), S("8 mm"), S("90 deg"))
    h.setPositionByPoint(top, P(6.5, 2, 2)); h.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
    H.add(h)

    def edge_at(x, y, z):
        for e in root.bRepBodies.itemByName("Block").edges:
            if e.startVertex is None or e.endVertex is None:
                continue
            a, c = e.startVertex.geometry, e.endVertex.geometry
            p = P((a.x + c.x) / 2, (a.y + c.y) / 2, (a.z + c.z) / 2)
            if abs(p.x - x) < 1e-6 and abs(p.y - y) < 1e-6 and abs(p.z - z) < 1e-6:
                return e
        raise RuntimeError("no edge at %r" % ((x, y, z),))

    C = F.chamferFeatures
    ec = adsk.core.ObjectCollection.create(); ec.add(edge_at(4, 0, 2))
    ci = C.createInput2(); ci.chamferEdgeSets.addTwoDistancesChamferEdgeSet(ec, S("2 mm"), S("3 mm"), False, False)
    C.add(ci)
    ec = adsk.core.ObjectCollection.create(); ec.add(edge_at(4, 4, 2))
    ci = C.createInput2(); ci.chamferEdgeSets.addDistanceAndAngleChamferEdgeSet(ec, S("2 mm"), S("30 deg"), False, False)
    C.add(ci)

    # a quarter-turn revolve about a sketch line, as a second body beside the block
    sk2 = root.sketches.add(root.xZConstructionPlane); sk2.name = "Wedge"
    m = sk2.modelToSketchSpace
    L = sk2.sketchCurves.sketchLines
    axis = L.addByTwoPoints(m(P(10, 0, 0)), m(P(10, 0, 2))); axis.isConstruction = True
    L.addTwoPointRectangle(m(P(11, 0, 0)), m(P(13, 0, 1.5)))
    prof = max(sk2.profiles, key=lambda p: p.areaProperties().area)
    ri = F.revolveFeatures.createInput(prof, axis, OP.NewBodyFeatureOperation)
    ri.setAngleExtent(False, S("90 deg"))
    w = F.revolveFeatures.add(ri).bodies.item(0); w.name = "Wedge"
    print("built", des.timeline.count, "items;", [(b.name, round(b.volume * 1000.0, 6)) for b in root.bRepBodies],
          "wedge centroid", [round(v * 10, 3) for v in w.physicalProperties.centerOfMass.asArray()])
