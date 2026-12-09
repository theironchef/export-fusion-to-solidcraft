import adsk.core, adsk.fusion, math
def run(_):
    app = adsk.core.Application.get()
    app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    des = adsk.fusion.Design.cast(app.activeProduct)
    des.designType = adsk.fusion.DesignTypes.ParametricDesignType
    root = des.rootComponent
    VI = adsk.core.ValueInput; P = adsk.core.Point3D.create; F = root.features
    up = des.userParameters
    for n, e in (("FlangeR", "30 mm"), ("BoreR", "10 mm"), ("FlangeT", "8 mm"), ("BoltDia", "5 mm"), ("BoltN", "6")):
        up.add(n, VI.createByString(e), "" if n == "BoltN" else "mm", "")
    # revolve profile on XZ: x 1..3 cm, height 0.8 cm (sketch y maps to -z on XZ plane, so use modelToSketchSpace)
    sk = root.sketches.add(root.xZConstructionPlane); sk.name = "Section"
    m = sk.modelToSketchSpace
    L = sk.sketchCurves.sketchLines
    pts = [m(P(1, 0, 0)), m(P(3, 0, 0)), m(P(3, 0, 0.8)), m(P(1, 0, 0.8))]
    l = [L.addByTwoPoints(pts[i], pts[(i + 1) % 4]) for i in range(4)]
    for i in range(4):
        sk.geometricConstraints.addCoincident(l[i].endSketchPoint, l[(i + 1) % 4].startSketchPoint)
    ri = F.revolveFeatures.createInput(sk.profiles.item(0), root.zConstructionAxis, adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    ri.setAngleExtent(False, VI.createByString("360 deg"))
    rev = F.revolveFeatures.add(ri)
    body = rev.bodies.item(0); body.name = "Flange"
    # chamfer the outer top edge (circle r 3 at z 0.8)
    edge = [e for e in body.edges if e.geometry.curveType == adsk.core.Curve3DTypes.Circle3DCurveType and abs(e.geometry.radius - 3) < 1e-6 and abs(e.geometry.center.z - 0.8) < 1e-6][0]
    ec = adsk.core.ObjectCollection.create(); ec.add(edge)
    ci = F.chamferFeatures.createInput2()
    ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(ec, VI.createByString("1 mm"), False)
    F.chamferFeatures.add(ci)
    # a simple through hole on the top face at r = 2 cm
    top = max([f for f in body.faces if f.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType], key=lambda f: f.centroid.z)
    hi = F.holeFeatures.createSimpleInput(VI.createByString("BoltDia"))
    hi.setPositionByPoint(top, P(2, 0, 0.8))
    hi.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
    hole = F.holeFeatures.add(hi)
    # circular pattern of the hole about Z
    oc = adsk.core.ObjectCollection.create(); oc.add(hole)
    pi_ = F.circularPatternFeatures.createInput(oc, root.zConstructionAxis)
    pi_.quantity = VI.createByString("BoltN")
    pi_.totalAngle = VI.createByString("360 deg")
    pi_.isSymmetric = False
    F.circularPatternFeatures.add(pi_)
    print("built", des.timeline.count, "items; volume mm3", body.volume * 1000.0, "faces", body.faces.count)
