"""Extrude: two sides, symmetric, taper. Combine: join, and intersect keeping the tool. Run inside Fusion."""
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
    X = F.extrudeFeatures
    des.userParameters.add("Up", VI.createByString("10 mm"), "mm", "")
    des.userParameters.add("Down", VI.createByString("4 mm"), "mm", "")

    # two sides: 10 up, 4 down
    sk = root.sketches.add(root.xYConstructionPlane); sk.name = "Base"
    sk.sketchCurves.sketchLines.addTwoPointRectangle(P(0, 0, 0), P(6, 4, 0))
    i = X.createInput(sk.profiles.item(0), OP.NewBodyFeatureOperation)
    i.setTwoSidesExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString("Up")),
                        adsk.fusion.DistanceExtentDefinition.create(VI.createByString("Down")))
    base = X.add(i).bodies.item(0); base.name = "Base"

    # symmetric, whole length 30 mm, a round bar through the block along y (sketch on XZ)
    sk2 = root.sketches.add(root.xZConstructionPlane); sk2.name = "Bar"
    sk2.sketchCurves.sketchCircles.addByCenterRadius(sk2.modelToSketchSpace(P(3, 0, 0.3)), 0.25)
    i = X.createInput(sk2.profiles.item(0), OP.NewBodyFeatureOperation)
    i.setSymmetricExtent(VI.createByString("30 mm"), True)
    bar = X.add(i).bodies.item(0); bar.name = "Bar"

    # tapered boss on top, 8 mm tall, drafted in by 10 degrees, joined at once
    sk3 = root.sketches.add(root.xYConstructionPlane); sk3.name = "Boss"
    sk3.sketchCurves.sketchLines.addTwoPointRectangle(P(1, 1, 0), P(3, 3, 0))
    i = X.createInput(sk3.profiles.item(0), OP.NewBodyFeatureOperation)
    i.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString("8 mm")),
                       adsk.fusion.ExtentDirections.PositiveExtentDirection, VI.createByString("-10 deg"))
    i.startExtent = adsk.fusion.OffsetStartDefinition.create(VI.createByString("Up"))
    boss = X.add(i).bodies.item(0); boss.name = "Boss"

    # join the boss to the base (tool removed)
    t = adsk.core.ObjectCollection.create(); t.add(boss)
    c = F.combineFeatures.createInput(base, t); c.operation = OP.JoinFeatureOperation; c.isKeepToolBodies = False
    F.combineFeatures.add(c)

    # a block that overlaps the base's corner, intersected with the bar... : keep it simple:
    # 'Clip' box intersected with the base's copy is not available, so intersect Bar with a box and keep the box
    sk4 = root.sketches.add(root.xYConstructionPlane); sk4.name = "Clip"
    sk4.sketchCurves.sketchLines.addTwoPointRectangle(P(2, -1, 0), P(4, 1, 0))
    i = X.createInput(sk4.profiles.item(0), OP.NewBodyFeatureOperation)
    i.setSymmetricExtent(VI.createByString("6 mm"), False)
    clip = X.add(i).bodies.item(0); clip.name = "Clip"
    t = adsk.core.ObjectCollection.create(); t.add(clip)
    c = F.combineFeatures.createInput(bar, t); c.operation = OP.IntersectFeatureOperation; c.isKeepToolBodies = True
    F.combineFeatures.add(c)
    print("built", des.timeline.count, "items;", [(b.name, round(b.volume * 1000.0, 6)) for b in root.bRepBodies])
