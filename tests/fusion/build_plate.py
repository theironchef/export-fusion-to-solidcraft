import adsk.core, adsk.fusion, traceback
def run(_):
    app = adsk.core.Application.get()
    for d in list(app.documents):
        if not d.isSaved and d.name.startswith('Untitled'):
            try: d.close(False)
            except Exception: pass
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    des = adsk.fusion.Design.cast(app.activeProduct)
    des.designType = adsk.fusion.DesignTypes.ParametricDesignType
    root = des.rootComponent
    VI = adsk.core.ValueInput
    up = des.userParameters
    for n, e in (("PlateLen", "80 mm"), ("PlateWid", "50 mm"), ("PlateThk", "10 mm"), ("CornerRad", "4 mm"), ("HoleDia", "6 mm")):
        up.add(n, VI.createByString(e), "mm", "")
    P = adsk.core.Point3D.create
    sk = root.sketches.add(root.xYConstructionPlane); sk.name = "Outline"
    ls = sk.sketchCurves.sketchLines.addTwoPointRectangle(P(0, 0, 0), P(8, 5, 0))
    gc = sk.geometricConstraints
    gc.addHorizontal(ls.item(0)); gc.addHorizontal(ls.item(2)); gc.addVertical(ls.item(1)); gc.addVertical(ls.item(3))
    gc.addCoincident(ls.item(0).startSketchPoint, sk.originPoint)
    d1 = sk.sketchDimensions.addDistanceDimension(ls.item(0).startSketchPoint, ls.item(0).endSketchPoint, adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation, P(4, -1, 0))
    d1.parameter.expression = "PlateLen"
    d2 = sk.sketchDimensions.addDistanceDimension(ls.item(1).startSketchPoint, ls.item(1).endSketchPoint, adsk.fusion.DimensionOrientations.VerticalDimensionOrientation, P(9, 2.5, 0))
    d2.parameter.expression = "PlateWid"
    ex = root.features.extrudeFeatures
    e1 = ex.addSimple(sk.profiles.item(0), VI.createByString("PlateThk"), adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    body = e1.bodies.item(0); body.name = "Plate"
    edges = adsk.core.ObjectCollection.create()
    for e in body.edges:
        g = e.geometry
        if g.curveType == adsk.core.Curve3DTypes.Line3DCurveType and abs(e.startVertex.geometry.z - e.endVertex.geometry.z) > 0.5:
            edges.add(e)
    fi = root.features.filletFeatures.createInput()
    fi.addConstantRadiusEdgeSet(edges, VI.createByString("CornerRad"), False)
    root.features.filletFeatures.add(fi)
    top = max(body.faces, key=lambda f: f.centroid.z)
    sk2 = root.sketches.add(top); sk2.name = "Hole"
    c = sk2.sketchCurves.sketchCircles.addByCenterRadius(sk2.modelToSketchSpace(P(1.5, 1.5, 1.0)), 0.3)
    dd = sk2.sketchDimensions.addDiameterDimension(c, P(2.5, 2.5, 0)); dd.parameter.expression = "HoleDia"
    prof = min(sk2.profiles, key=lambda p: p.areaProperties().area)
    ei = ex.createInput(prof, adsk.fusion.FeatureOperations.CutFeatureOperation)
    ei.setAllExtent(adsk.fusion.ExtentDirections.NegativeExtentDirection)
    e2 = ex.add(ei)
    print("built", des.timeline.count, "items; volume mm3", body.volume * 1000.0)
