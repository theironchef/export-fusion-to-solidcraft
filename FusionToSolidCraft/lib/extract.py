"""Read the open Fusion design's parameters and timeline into the neutral
model that emit.py turns into a SolidCraft script.

Runs inside Fusion only (it imports adsk). Fusion's own units are cm and
radians; everything written here is mm and degrees.

Each feature is read with the timeline rolled to just before it, because a
fillet's edges or a shell's faces no longer exist after the feature. The
marker is put back at the end.
"""

import math
import traceback

import adsk.core
import adsk.fusion

CM = 10.0  # cm -> mm
ANGLE_UNITS = ("deg", "rad", "grad")


def _is(obj, cls):
    try:
        return obj is not None and obj.objectType == cls.classType()
    except Exception:
        return False


def _p3(p):
    return [p.x * CM, p.y * CM, p.z * CM]


def _p2(p):
    return [p.x * CM, p.y * CM]


def _v3(v):
    n = math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z) or 1.0
    return [v.x / n, v.y / n, v.z / n]


def _value(param, kind=None):
    """A Fusion parameter as {"v", "expr", "kind"} in mm or degrees."""
    if param is None:
        return None
    unit = (param.unit or "").strip()
    if kind is None:
        kind = "angle" if unit in ANGLE_UNITS else ("count" if unit == "" else "length")
    v = param.value
    if kind == "angle":
        v = math.degrees(v)
    elif kind == "length":
        v = v * CM
    return {"v": v, "expr": param.expression, "kind": kind}


def _all_extent(extent):
    """A hole's "All" extent, which Fusion reports as AllExtentDefinition, not ThroughAllExtentDefinition."""
    try:
        return extent.objectType.split("::")[-1] == "AllExtentDefinition"
    except Exception:
        return False


def _same(a, b):
    try:
        return a == b
    except Exception:
        return False


class SketchIndex:
    """Gives every curve and point of a sketch a stable key. The curves are
    listed in a fixed order, so the same sketch gives the same keys whenever
    it is read: once for its own geometry, again for a profile that uses it."""

    def __init__(self, sketch):
        self.sketch = sketch
        curves = sketch.sketchCurves
        self.curves = []  # (key, kind, entity)
        for kind, coll in (("line", curves.sketchLines), ("circle", curves.sketchCircles),
                           ("arc", curves.sketchArcs), ("ellipse", curves.sketchEllipses),
                           ("spline", curves.sketchFittedSplines)):
            for i in range(coll.count):
                self.curves.append(("%s:%d" % (kind, i), kind, coll.item(i)))
        try:
            coll = curves.sketchControlPointSplines
            for i in range(coll.count):
                self.curves.append(("cpspline:%d" % i, "spline", coll.item(i)))
        except Exception:
            pass
        self.other = 0
        for coll in (curves.sketchEllipticalArcs, curves.sketchConicCurves, curves.sketchFixedSplines):
            try:
                self.other += coll.count
            except Exception:
                pass
        self.points = []  # entities; the token is the index
        self.buckets = {}

    def curve_key(self, entity):
        for key, _kind, ent in self.curves:
            if _same(ent, entity):
                return key
        return None

    def point_token(self, point):
        if point is None:
            return None
        g = point.geometry
        bucket = (round(g.x, 7), round(g.y, 7))
        for token in self.buckets.get(bucket, []):
            if _same(self.points[token], point):
                return token
        self.points.append(point)
        self.buckets.setdefault(bucket, []).append(len(self.points) - 1)
        return len(self.points) - 1


class Extractor:
    def __init__(self, design):
        self.design = design
        self.items = []
        self.warnings = []

    # ---- sketches -----------------------------------------------------

    def sketch(self, sk):
        index = SketchIndex(sk)
        item = {"type": "sketch", "name": sk.name,
                "plane": {"origin": _p3(sk.origin), "x_dir": _v3(sk.xDirection), "y_dir": _v3(sk.yDirection)},
                "origin_point": index.point_token(sk.originPoint),
                "entities": [], "constraints": [], "dimensions": []}
        for key, kind, ent in index.curves:
            e = {"key": key, "kind": kind, "construction": bool(ent.isConstruction)}
            try:
                if kind == "line":
                    e["start"], e["end"] = _p2(ent.startSketchPoint.geometry), _p2(ent.endSketchPoint.geometry)
                    e["points"] = {"start": index.point_token(ent.startSketchPoint),
                                   "end": index.point_token(ent.endSketchPoint)}
                elif kind == "circle":
                    e["center"], e["radius"] = _p2(ent.centerSketchPoint.geometry), ent.radius * CM
                    e["points"] = {"center": index.point_token(ent.centerSketchPoint)}
                elif kind == "arc":
                    start, end = ent.startSketchPoint, ent.endSketchPoint
                    # The script's arcs run counter-clockwise from start to end.
                    if ent.geometry.normal.z < 0:
                        start, end = end, start
                    e["center"] = _p2(ent.centerSketchPoint.geometry)
                    e["start"], e["end"] = _p2(start.geometry), _p2(end.geometry)
                    e["points"] = {"center": index.point_token(ent.centerSketchPoint),
                                   "start": index.point_token(start), "end": index.point_token(end)}
                elif kind == "ellipse":
                    c, axis = ent.centerSketchPoint.geometry, ent.majorAxis
                    n = math.sqrt(axis.x ** 2 + axis.y ** 2) or 1.0
                    r = ent.majorAxisRadius
                    e["center"] = _p2(c)
                    e["major_end"] = [(c.x + axis.x / n * r) * CM, (c.y + axis.y / n * r) * CM]
                    e["minor_radius"] = ent.minorAxisRadius * CM
                elif kind == "spline":
                    try:
                        pts = ent.fitPoints
                        e["fit_points"] = [_p2(pts.item(i).geometry) for i in range(pts.count)]
                        e["closed"] = bool(ent.isClosed)
                    except Exception:
                        pass  # a control-point spline has no fit points
                    # The curve itself. The two programs fit a spline through points differently,
                    # so the exact curve is what reproduces the shape.
                    ok, cps, degree, knots, rational, weights, periodic = ent.geometry.getData()
                    if ok:
                        e["nurbs"] = {"degree": int(degree), "knots": [float(k) for k in knots],
                                      "points": [_p2(c) for c in cps],
                                      "weights": [float(w) for w in weights] if rational else None,
                                      "periodic": bool(periodic)}
            except Exception:
                self.warnings.append("%s: %s could not be read" % (sk.name, key))
                e = {"key": key, "kind": "unreadable"}
            item["entities"].append(e)
        if index.other:
            item["entities"].append({"key": "other", "kind": "elliptical arc, conic or fixed spline (%d)" % index.other})
        pts = sk.sketchPoints
        for i in range(pts.count):
            p = pts.item(i)
            try:
                if _same(p, sk.originPoint) or p.connectedEntities is not None and p.connectedEntities.count > 0:
                    continue
            except Exception:
                pass
            item["entities"].append({"key": "point:%d" % i, "kind": "point", "at": _p2(p.geometry),
                                     "token": index.point_token(p)})
        self.constraints(sk, index, item)
        self.dimensions(sk, index, item)
        self.items.append(item)

    def _ref(self, index, entity):
        """A curve or point of the sketch as the model names it, or None."""
        if entity is None:
            return None
        if _is(entity, adsk.fusion.SketchPoint):
            return {"point": index.point_token(entity)}
        key = index.curve_key(entity)
        return {"curve": key} if key else None

    def constraints(self, sk, index, item):
        f = adsk.fusion
        cons = sk.geometricConstraints
        for i in range(cons.count):
            c = cons.item(i)
            try:
                out = None
                if _is(c, f.HorizontalConstraint) or _is(c, f.VerticalConstraint):
                    key = index.curve_key(c.line)
                    if key:
                        out = {"kind": "horizontal" if _is(c, f.HorizontalConstraint) else "vertical", "line": key}
                elif _is(c, f.HorizontalPointsConstraint) or _is(c, f.VerticalPointsConstraint):
                    out = {"kind": "horizontal" if _is(c, f.HorizontalPointsConstraint) else "vertical",
                           "points": [index.point_token(c.pointOne), index.point_token(c.pointTwo)]}
                elif _is(c, f.ParallelConstraint) or _is(c, f.PerpendicularConstraint) or _is(c, f.CollinearConstraint):
                    kind = ("parallel" if _is(c, f.ParallelConstraint) else
                            "perpendicular" if _is(c, f.PerpendicularConstraint) else "collinear")
                    out = {"kind": kind, "a": self._ref(index, c.lineOne), "b": self._ref(index, c.lineTwo)}
                elif _is(c, f.TangentConstraint) or _is(c, f.EqualConstraint):
                    out = {"kind": "tangent" if _is(c, f.TangentConstraint) else "equal",
                           "a": self._ref(index, c.curveOne), "b": self._ref(index, c.curveTwo)}
                elif _is(c, f.ConcentricConstraint):
                    out = {"kind": "concentric", "a": self._ref(index, c.entityOne), "b": self._ref(index, c.entityTwo)}
                elif _is(c, f.CoincidentConstraint):
                    out = {"kind": "coincident", "a": self._ref(index, c.point), "b": self._ref(index, c.entity)}
                elif _is(c, f.MidPointConstraint):
                    key = index.curve_key(c.midPointCurve)
                    if key and key.startswith("line"):
                        out = {"kind": "midpoint", "point": index.point_token(c.point), "line": key}
                elif _is(c, f.SymmetryConstraint):
                    key = index.curve_key(c.symmetryLine)
                    if key:
                        out = {"kind": "symmetry", "a": self._ref(index, c.entityOne),
                               "b": self._ref(index, c.entityTwo), "line": key}
                if out and all(v is not None for v in out.values()):
                    item["constraints"].append(out)
            except Exception:
                pass  # a constraint on geometry we do not read

    def dimensions(self, sk, index, item):
        f = adsk.fusion
        dims = sk.sketchDimensions
        for i in range(dims.count):
            d = dims.item(i)
            try:
                if not d.isDriving:
                    continue
                out = None
                if _is(d, f.SketchLinearDimension):
                    o = d.orientation
                    kind = ("horizontal" if o == f.DimensionOrientations.HorizontalDimensionOrientation else
                            "vertical" if o == f.DimensionOrientations.VerticalDimensionOrientation else "distance")
                    out = {"type": kind, "entities": [self._ref(index, d.entityOne), self._ref(index, d.entityTwo)]}
                elif _is(d, f.SketchOffsetDimension):
                    out = {"type": "distance", "entities": [self._ref(index, d.line), self._ref(index, d.entityTwo)]}
                elif _is(d, f.SketchDiameterDimension):
                    out = {"type": "diameter", "entities": [self._ref(index, d.entity)]}
                elif _is(d, f.SketchRadialDimension):
                    out = {"type": "radius", "entities": [self._ref(index, d.entity)]}
                elif _is(d, f.SketchAngularDimension):
                    out = {"type": "angle", "entities": [self._ref(index, d.lineOne), self._ref(index, d.lineTwo)]}
                if out and all(e is not None for e in out["entities"]):
                    out["value"] = _value(d.parameter)
                    item["dimensions"].append(out)
            except Exception:
                pass

    # ---- shared readers -----------------------------------------------

    def profiles(self, profile):
        """(sketch name, [{curves}], sign): sign is -1 when Fusion's positive
        side is against the sketch's own x cross y."""
        profs = []
        if _is(profile, adsk.fusion.Profile):
            profs = [profile]
        elif _is(profile, adsk.core.ObjectCollection):
            profs = [profile.item(i) for i in range(profile.count)]
        profs = [p for p in profs if _is(p, adsk.fusion.Profile)]
        if not profs:
            return None, [], 1
        sk = profs[0].parentSketch
        index = SketchIndex(sk)
        out = []
        for prof in profs:
            loops = prof.profileLoops
            for i in range(loops.count):
                loop = loops.item(i)
                if not loop.isOuter:
                    continue
                keys = []
                pcs = loop.profileCurves
                for j in range(pcs.count):
                    key = index.curve_key(pcs.item(j).sketchEntity)
                    if key is None:
                        key = "missing"
                    if key not in keys:
                        keys.append(key)
                out.append({"curves": keys})
        sign = 1
        try:
            n = profs[0].plane.normal
            z = sk.xDirection.crossProduct(sk.yDirection)
            if n.dotProduct(z) < 0:
                sign = -1
        except Exception:
            pass
        return sk.name, out, sign

    def operation(self, feat):
        ops = adsk.fusion.FeatureOperations
        return {ops.JoinFeatureOperation: "join", ops.CutFeatureOperation: "cut",
                ops.IntersectFeatureOperation: "intersect", ops.NewBodyFeatureOperation: "new",
                ops.NewComponentFeatureOperation: "new"}.get(feat.operation, "new")

    def new_bodies(self, feat):
        try:
            bodies = feat.bodies
            return [bodies.item(i).name for i in range(bodies.count)]
        except Exception:
            return []

    def axis(self, entity):
        f = adsk.fusion
        try:
            if _is(entity, f.SketchLine):
                index = SketchIndex(entity.parentSketch)
                g = entity.worldGeometry
                d = g.startPoint.vectorTo(g.endPoint)
                return {"kind": "sketch_line", "sketch": entity.parentSketch.name,
                        "key": index.curve_key(entity), "origin": _p3(g.startPoint), "dir": _v3(d)}
            g = entity.geometry
            if _is(g, adsk.core.InfiniteLine3D):
                return {"kind": "world", "origin": _p3(g.origin), "dir": _v3(g.direction)}
            if _is(g, adsk.core.Line3D):
                return {"kind": "world", "origin": _p3(g.startPoint), "dir": _v3(g.startPoint.vectorTo(g.endPoint))}
            if hasattr(g, "axis") and hasattr(g, "origin"):  # cylinder or cone face
                return {"kind": "world", "origin": _p3(g.origin), "dir": _v3(g.axis)}
            if _is(g, adsk.core.Circle3D) or _is(g, adsk.core.Arc3D):
                return {"kind": "world", "origin": _p3(g.center), "dir": _v3(g.normal)}
        except Exception:
            pass
        return None

    def edge_point(self, edge):
        ev = edge.evaluator
        ok, t0, t1 = ev.getParameterExtents()
        ok, p = ev.getPointAtParameter((t0 + t1) / 2.0)
        return _p3(p)

    def edges(self, collection):
        """Mid points of the edges in a selection; a face stands for its edges."""
        points, body = [], None
        for i in range(collection.count):
            ent = collection.item(i)
            found = []
            if _is(ent, adsk.fusion.BRepEdge):
                found = [ent]
            elif _is(ent, adsk.fusion.BRepFace):
                found = [ent.edges.item(j) for j in range(ent.edges.count)]
            for edge in found:
                points.append(self.edge_point(edge))
                body = body or edge.body.name
        return points, body

    def sources(self, entities, item):
        bodies, features, other = [], [], 0
        for i in range(entities.count):
            ent = entities.item(i)
            if _is(ent, adsk.fusion.BRepBody):
                bodies.append(ent.name)
            elif hasattr(ent, "timelineObject") and hasattr(ent, "name"):
                features.append(ent.name)
            else:
                other += 1
        if bodies:
            item["bodies"] = bodies
        elif features:
            item["features"] = features
        if other:
            item["skipped_sources"] = other

    # ---- features -----------------------------------------------------

    def extrude(self, feat, item):
        f = adsk.fusion
        sketch, profs, sign = self.profiles(feat.profile)
        if not profs:
            return self.unsupported(feat, item, "its profile is not a sketch profile")
        item.update({"type": "extrude", "sketch": sketch, "profiles": profs, "operation": self.operation(feat)})

        def side(extent, taper):
            if _is(extent, f.DistanceExtentDefinition):
                return {"distance": _value(extent.distance), "taper": _value(taper, "angle")}
            if _is(extent, f.ThroughAllExtentDefinition) or _all_extent(extent):
                return {"through_all": True}
            return None

        kind = feat.extentType
        if kind == f.FeatureExtentTypes.SymmetricFeatureExtentType:
            sym = feat.symmetricExtent
            dist = _value(sym.distance)
            if not sym.isFullLength:  # Fusion's value is one half; the script's is the whole
                dist = {"v": dist["v"] * 2, "expr": "(%s) * 2" % dist["expr"], "kind": "length"}
            item.update({"direction": "symmetric", "distance": dist, "taper": _value(sym.taperAngle, "angle")})
            return
        one = side(feat.extentOne, feat.taperAngleOne)
        if one is None:
            return self.unsupported(feat, item, "it ends on an object (To Object), which is not exported yet")
        positive = sign > 0
        if "distance" in one and one["distance"]["v"] < 0:
            positive = not positive
            d = one["distance"]
            one["distance"] = {"v": -d["v"], "expr": "-(%s)" % d["expr"], "kind": "length"}
        if "through_all" in one:
            try:
                if not feat.extentOne.isPositiveDirection:
                    positive = not positive
            except Exception:
                pass
        item["direction"] = "positive" if positive else "negative"
        item.update(one)
        if kind == f.FeatureExtentTypes.TwoSidesFeatureExtentType:
            two = side(feat.extentTwo, feat.taperAngleTwo)
            if two is None:
                return self.unsupported(feat, item, "its second side ends on an object, which is not exported yet")
            if "through_all" in two:
                item["through_all2"] = True
            else:
                item["distance2"] = two["distance"]
        try:
            start = feat.startExtent
            if _is(start, f.OffsetStartDefinition):
                off = _value(start.offset)
                if sign < 0:
                    off = {"v": -off["v"], "expr": "-(%s)" % off["expr"], "kind": "length"}
                item["start_offset"] = off
            elif not _is(start, f.ProfilePlaneStartDefinition):
                return self.unsupported(feat, item, "it starts from an object, which is not exported yet")
        except Exception:
            pass

    def revolve(self, feat, item):
        sketch, profs, _sign = self.profiles(feat.profile)
        if not profs:
            return self.unsupported(feat, item, "its profile is not a sketch profile")
        axis = self.axis(feat.axis)
        if axis is None:
            return self.unsupported(feat, item, "its axis could not be read")
        item.update({"type": "revolve", "sketch": sketch, "profiles": profs, "axis": axis,
                     "operation": self.operation(feat)})
        ext = feat.extentDefinition
        if _is(ext, adsk.fusion.AngleExtentDefinition):
            item["angle"] = _value(ext.angle, "angle")
            item["symmetric"] = bool(ext.isSymmetric)
        else:
            return self.unsupported(feat, item, "only a revolve by an angle is exported yet")

    def fillet(self, feat, item):
        f = adsk.fusion
        item.update({"type": "fillet", "sets": []})
        sets = feat.edgeSets
        for i in range(sets.count):
            s = sets.item(i)
            if not _is(s, f.ConstantRadiusFilletEdgeSet):
                item.setdefault("skipped_sets", 0)
                item["skipped_sets"] += 1
                continue
            points, body = self.edges(s.edges)
            chain = True
            for owner in (s, feat):
                try:
                    chain = bool(owner.isTangentChain)
                    break
                except Exception:
                    continue
            item["sets"].append({"edges": points, "radius": _value(s.radius), "tangent_chain": chain, "body": body})

    def chamfer(self, feat, item):
        f = adsk.fusion
        item.update({"type": "chamfer", "sets": []})
        sets = feat.edgeSets
        for i in range(sets.count):
            s = sets.item(i)
            points, body = self.edges(s.edges)
            out = {"edges": points, "body": body}
            try:
                out["tangent_chain"] = bool(s.isTangentChain)
            except Exception:
                out["tangent_chain"] = True
            if _is(s, f.EqualDistanceChamferEdgeSet):
                out["distance"] = _value(s.distance)
            elif _is(s, f.TwoDistancesChamferEdgeSet):
                out["distance"], out["distance2"] = _value(s.distanceOne), _value(s.distanceTwo)
            elif _is(s, f.DistanceAndAngleChamferEdgeSet):
                out["distance"], out["angle"] = _value(s.distance), _value(s.angle, "angle")
            else:
                continue
            item["sets"].append(out)

    def shell(self, feat, item):
        item.update({"type": "shell", "faces": [], "inside": _value(feat.insideThickness),
                     "outside": _value(feat.outsideThickness)})
        try:
            item["tangent_chain"] = bool(feat.isTangentChain)
        except Exception:
            pass
        ents = feat.inputEntities
        for i in range(ents.count):
            ent = ents.item(i)
            if _is(ent, adsk.fusion.BRepFace):
                item["faces"].append(_p3(ent.pointOnFace))
                item["body"] = ent.body.name
            elif _is(ent, adsk.fusion.BRepBody):
                item["body"] = ent.name

    def combine(self, feat, item):
        tools = feat.toolBodies
        item.update({"type": "combine", "target": feat.targetBody.name,
                     "tools": [tools.item(i).name for i in range(tools.count)],
                     "operation": self.operation(feat), "keep_tools": bool(feat.isKeepToolBodies)})

    def mirror(self, feat, item):
        item["type"] = "mirror"
        self.sources(feat.inputEntities, item)
        g = feat.mirrorPlane.geometry
        item["plane"] = {"origin": _p3(g.origin), "normal": _v3(g.normal)}
        try:
            item["combine"] = bool(feat.isCombine)
        except Exception:
            pass

    def pattern_circular(self, feat, item):
        item["type"] = "pattern_circular"
        self.sources(feat.inputEntities, item)
        axis = self.axis(feat.axis)
        if axis is None:
            return self.unsupported(feat, item, "its axis could not be read")
        item.update({"axis": axis, "count": _value(feat.quantity, "count"),
                     "angle": _value(feat.totalAngle, "angle"), "symmetric": bool(feat.isSymmetric)})

    def pattern_rectangular(self, feat, item):
        item["type"] = "pattern_rectangular"
        self.sources(feat.inputEntities, item)
        item["extent"] = feat.patternDistanceType == adsk.fusion.PatternDistanceType.ExtentPatternDistanceType
        for n, entity, count, dist, sym in (
                ("1", feat.directionOneEntity, feat.quantityOne, feat.distanceOne, "isSymmetricInDirectionOne"),
                ("2", feat.directionTwoEntity, feat.quantityTwo, feat.distanceTwo, "isSymmetricInDirectionTwo")):
            if entity is None or count is None:
                continue
            axis = self.axis(entity)
            if axis is None:
                if n == "1":
                    return self.unsupported(feat, item, "its direction could not be read")
                continue
            if n == "2" and count.value <= 1:
                continue
            item["dir" + n] = axis["dir"]
            item["count" + n] = _value(count, "count")
            item["distance" + n] = _value(dist)
            try:
                item["symmetric" + n] = bool(getattr(feat, sym))
            except Exception:
                pass

    def hole(self, feat, item):
        f = adsk.fusion
        item.update({"type": "hole", "positions": [], "direction": _v3(feat.direction),
                     "diameter": _value(feat.holeDiameter)})
        try:
            pts = feat.holePositionDefinition.sketchPoints
            item["positions"] = [_p3(pts.item(i).worldGeometry) for i in range(pts.count)]
        except Exception:
            pass
        if not item["positions"]:
            item["positions"] = [_p3(feat.position)]
        ext = feat.extentDefinition
        if _is(ext, f.DistanceExtentDefinition):
            item["depth"] = _value(ext.distance)
            item["tip_angle"] = _value(feat.tipAngle, "angle")
        elif not (_is(ext, f.ThroughAllExtentDefinition) or _all_extent(ext)):
            return self.unsupported(feat, item, "it ends on an object, which is not exported yet")
        kind = feat.holeType
        if kind == f.HoleTypes.CounterboreHoleType:
            item.update({"hole_type": "counterbore", "cb_diameter": _value(feat.counterboreDiameter),
                         "cb_depth": _value(feat.counterboreDepth)})
        elif kind == f.HoleTypes.CountersinkHoleType:
            item.update({"hole_type": "countersink", "cs_diameter": _value(feat.countersinkDiameter),
                         "cs_angle": _value(feat.countersinkAngle, "angle")})
        else:
            item["hole_type"] = "simple"

    def unsupported(self, entity, item, reason="not exported yet"):
        kind = "feature"
        try:
            kind = entity.objectType.split("::")[-1]
        except Exception:
            pass
        name = item.get("name", "?")
        item.clear()
        item.update({"type": "unsupported", "name": name, "fusion_type": kind, "reason": reason})

    # ---- timeline -----------------------------------------------------

    def one(self, tl_item):
        f = adsk.fusion
        try:
            entity = tl_item.entity
        except Exception:
            entity = None
        name = tl_item.name
        if entity is None:
            self.items.append({"type": "unsupported", "name": name, "fusion_type": "timeline item",
                               "reason": "it has no feature behind it"})
            return
        if tl_item.isSuppressed:
            self.items.append({"type": "unsupported", "name": name, "fusion_type": entity.objectType.split("::")[-1],
                               "reason": "suppressed in Fusion; left out"})
            return
        if _is(entity, f.Sketch):
            self.sketch(entity)
            return
        if _is(entity, f.ConstructionPlane) or _is(entity, f.ConstructionAxis) or _is(entity, f.ConstructionPoint):
            return  # read through the sketches and features that use them
        readers = ((f.ExtrudeFeature, self.extrude), (f.RevolveFeature, self.revolve),
                   (f.FilletFeature, self.fillet), (f.ChamferFeature, self.chamfer),
                   (f.ShellFeature, self.shell), (f.CombineFeature, self.combine),
                   (f.MirrorFeature, self.mirror), (f.CircularPatternFeature, self.pattern_circular),
                   (f.RectangularPatternFeature, self.pattern_rectangular), (f.HoleFeature, self.hole))
        item = {"name": name}
        reader = next((r for cls, r in readers if _is(entity, cls)), None)
        if reader is None:
            self.unsupported(entity, item)
            self.items.append(item)
            return
        try:
            tl_item.rollTo(True)  # the feature's inputs exist only before it
            reader(entity, item)
        except Exception:
            self.warnings.append("%s: %s" % (name, traceback.format_exc(limit=2).strip().splitlines()[-1]))
            self.unsupported(entity, item, "it could not be read")
        if item.get("type") != "unsupported":
            try:
                tl_item.rollTo(False)
                item["new_bodies"] = self.new_bodies(entity)
            except Exception:
                pass
        self.items.append(item)

    def walk(self, timeline_like):
        for i in range(timeline_like.count):
            tl_item = timeline_like.item(i)
            if tl_item.isGroup:
                group = adsk.fusion.TimelineGroup.cast(tl_item)
                was_collapsed = group.isCollapsed
                group.isCollapsed = False
                self.walk(group)
                group.isCollapsed = was_collapsed
            else:
                self.one(tl_item)

    def run(self, progress=None):
        design = self.design
        model = {"source": {"design": design.parentDocument.name,
                            "fusion": adsk.core.Application.get().version},
                 "parameters": [], "timeline": self.items, "bodies": [], "warnings": self.warnings}
        params = design.userParameters
        for i in range(params.count):
            p = params.item(i)
            val = _value(p)
            model["parameters"].append({"name": p.name, "expression": p.expression, "unit": p.unit or "",
                                        "value": val["v"], "comment": p.comment or ""})
        timeline = design.timeline
        marker = timeline.markerPosition
        try:
            self.walk(timeline)
        finally:
            try:
                timeline.markerPosition = marker
            except Exception:
                self.warnings.append("the timeline marker could not be put back")
        moved = False
        comps = design.allComponents
        for i in range(comps.count):
            comp = comps.item(i)
            bodies = comp.bRepBodies
            for j in range(bodies.count):
                b = bodies.item(j)
                if b.isSolid:
                    row = {"name": b.name, "volume_mm3": b.volume * 1000.0, "area_mm2": b.area * 100.0}
                    try:
                        c = b.physicalProperties.centerOfMass
                        row["center_mm"] = [c.x * 10.0, c.y * 10.0, c.z * 10.0]
                    except Exception:
                        pass
                    model["bodies"].append(row)
        occs = design.rootComponent.allOccurrences
        for i in range(occs.count):
            if not occs.item(i).transform2.isEqualTo(adsk.core.Matrix3D.create()):
                moved = True
        if moved:
            self.warnings.append("components that are moved or turned are exported where they were modelled, "
                                 "not where they are placed")
        return model


def extract(design):
    return Extractor(design).run()
