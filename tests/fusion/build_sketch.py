"""Sketch relations and curves: parallel, perpendicular, tangent, equal, concentric, midpoint, collinear and
symmetry constraints; offset, radius and angle dimensions; an ellipse, a closed fit-point spline, a sketch
point and construction lines. Run inside Fusion."""
import math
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
    DO = adsk.fusion.DimensionOrientations

    # --- a plate: a quadrilateral with one rounded corner and two equal holes
    sk = root.sketches.add(root.xYConstructionPlane); sk.name = "Plate"
    L, A, Ci = sk.sketchCurves.sketchLines, sk.sketchCurves.sketchArcs, sk.sketchCurves.sketchCircles
    G, D = sk.geometricConstraints, sk.sketchDimensions
    bottom = L.addByTwoPoints(P(0, 0, 0), P(8, 0, 0))
    right = L.addByTwoPoints(bottom.endSketchPoint, P(8, 5, 0))
    top = L.addByTwoPoints(right.endSketchPoint, P(0, 5, 0))
    left = L.addByTwoPoints(top.endSketchPoint, bottom.startSketchPoint)
    G.addCoincident(bottom.startSketchPoint, sk.originPoint)
    G.addHorizontal(bottom)
    G.addPerpendicular(bottom, right)
    G.addParallel(bottom, top)
    G.addParallel(left, right)
    D.addDistanceDimension(bottom.startSketchPoint, bottom.endSketchPoint, DO.HorizontalDimensionOrientation, P(4, -1, 0))
    D.addOffsetDimension(bottom, top, P(-1, 2.5, 0))
    # a rounded corner: Fusion adds the two tangent constraints itself
    arc = A.addFillet(right, right.endSketchPoint.geometry, top, top.startSketchPoint.geometry, 1.0)
    D.addRadialDimension(arc, P(6, 4, 0))
    # centre line (construction), its foot at the bottom edge's middle
    mid = L.addByTwoPoints(P(4, 0, 0), P(4, 5, 0)); mid.isConstruction = True
    G.addMidPoint(mid.startSketchPoint, bottom)
    G.addPerpendicular(mid, bottom)
    c1 = Ci.addByCenterRadius(P(2, 2, 0), 0.5)
    c2 = Ci.addByCenterRadius(P(6, 2, 0), 0.6)
    G.addEqual(c1, c2)
    G.addSymmetry(c1.centerSketchPoint, c2.centerSketchPoint, mid)
    D.addDiameterDimension(c1, P(2, 3, 0))
    ring = Ci.addByCenterRadius(P(2.05, 2.02, 0), 0.9); ring.isConstruction = True
    G.addConcentric(ring, c1)
    # a slanted construction line from the origin, 30 degrees up from the bottom edge
    slant = L.addByTwoPoints(P(0, 0, 0), P(3, 1.8, 0)); slant.isConstruction = True
    G.addCoincident(slant.startSketchPoint, sk.originPoint)
    D.addAngularDimension(bottom, slant, P(2.5, 0.6, 0))
    # a short construction line collinear with the top edge, and a lone sketch point
    ext = L.addByTwoPoints(P(9, 5.2, 0), P(11, 5.1, 0)); ext.isConstruction = True
    G.addCollinear(ext, top)
    sk.sketchPoints.add(P(4, 2.5, 0))
    prof = max(sk.profiles, key=lambda p: p.areaProperties().area)
    plate = F.extrudeFeatures.addSimple(prof, S("6 mm"), OP.NewBodyFeatureOperation).bodies.item(0)
    plate.name = "Plate"

    # --- an ellipse and a closed spline, each extruded as its own body
    sk2 = root.sketches.add(root.xYConstructionPlane); sk2.name = "Oval"
    sk2.sketchCurves.sketchEllipses.add(P(14, 2, 0), P(16.5, 3, 0), P(13.6, 3, 0))
    oval = F.extrudeFeatures.addSimple(sk2.profiles.item(0), S("4 mm"), OP.NewBodyFeatureOperation).bodies.item(0)
    oval.name = "Oval"
    sk3 = root.sketches.add(root.xYConstructionPlane); sk3.name = "Blob"
    pts = adsk.core.ObjectCollection.create()
    for x, y in ((20, 0), (23, 1), (24, 4), (21, 5), (19, 3)):
        pts.add(P(x, y, 0))
    sp = sk3.sketchCurves.sketchFittedSplines.add(pts)
    sp.isClosed = True
    blob = F.extrudeFeatures.addSimple(sk3.profiles.item(0), S("3 mm"), OP.NewBodyFeatureOperation).bodies.item(0)
    blob.name = "Blob"
    print("built", des.timeline.count, "items;", [(b.name, round(b.volume * 1000.0, 4)) for b in root.bRepBodies],
          "constraints", sk.geometricConstraints.count, "dims", sk.sketchDimensions.count)
