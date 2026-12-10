"""Turn the neutral model that extract.py reads from Fusion into a SolidCraft
command script: {"commands": [{"command": ID, "params": {...}}, ...]}.

This module has no Fusion imports, so it runs and is tested from a shell.

Units in the neutral model: lengths in mm, angles in degrees, sketch
coordinates in the sketch's own x/y in mm, 3D points in world mm.
A value that can follow a parameter is {"v": number, "expr": text or None,
"kind": "length" | "angle" | "count"}.
"""

import math
import re

WORDS = {
    "mm", "cm", "m", "in", "ft", "deg", "rad",
    "sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sqrt", "abs",
    "min", "max", "floor", "ceil", "round", "pi", "PI",
}
NAMED_PLANES = {
    "XY": ((1, 0, 0), (0, 1, 0)),
    "XZ": ((1, 0, 0), (0, 0, -1)),
    "YZ": ((0, 1, 0), (0, 0, 1)),
}
CURVE_PREFIX = {"line": "l", "circle": "c", "arc": "a", "ellipse": "e", "spline": "s"}


def _r(x, digits=9):
    y = round(float(x), digits)
    return 0.0 if y == 0 else y


def _pt(p):
    return [_r(c) for c in p]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _close(a, b, tol=1e-9):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def _clamped_nurbs(nurbs):
    """Parameters for sketch.spline.control_knots, or None when the curve is not one that command takes.

    Fusion leaves out end knots (a closed fitted spline of degree 5 with 30 control points comes with 30
    knots, where a clamped vector has 36), so the vector is rebuilt: the interior knots as given, and each
    end repeated degree + 1 times."""
    if not nurbs:
        return None
    degree, knots, points = nurbs.get("degree"), nurbs.get("knots") or [], nurbs.get("points") or []
    weights = nurbs.get("weights")
    if weights and all(abs(w - weights[0]) <= 1e-12 * abs(weights[0]) for w in weights):
        weights = None  # every weight equal: a polynomial curve
    if not degree or degree < 1 or degree > 9 or len(points) < degree + 1 or not knots:
        return None
    if weights and degree != 2:
        return None
    lo, hi = knots[0], knots[-1]
    span = hi - lo
    if span <= 0:
        return None
    interior = [k for k in knots if lo + 1e-12 * span < k < hi - 1e-12 * span]
    if len(interior) + degree + 1 != len(points):
        return None
    out = {"degree": degree, "knots": [lo] * (degree + 1) + interior + [hi] * (degree + 1),
           "points": [_pt(p) for p in points]}
    if weights:
        out["weights"] = weights
    return out


class Emitter:
    def __init__(self, model, sketch_relations=True):
        self.model = model
        self.sketch_relations = sketch_relations
        self.commands = []
        self.notes = []          # what was left out or needs a look
        self.relation_steps = []  # indexes of constraint and dimension steps
        self.param_names = set()
        self.sketch_ids = {}     # sketch name -> {curve key: id}
        self.feature_names = {}  # Fusion feature name -> [emitted names]
        self.used_names = set()

    # ---- values -------------------------------------------------------

    def usable(self, expr):
        if not expr:
            return False
        for word in re.findall(r"[A-Za-z_][A-Za-z_0-9]*", expr):
            if word not in self.param_names and word not in WORDS:
                return False
        return True

    def names_parameter(self, expr):
        return any(w in self.param_names for w in re.findall(r"[A-Za-z_][A-Za-z_0-9]*", expr or ""))

    def value(self, val, negate=False, scale=None):
        """A field for a command: the expression when it names a parameter the
        script defines, otherwise the plain number."""
        if val is None:
            return None
        v, expr, kind = val.get("v"), val.get("expr"), val.get("kind", "length")
        if self.usable(expr) and self.names_parameter(expr):
            text = expr
            if scale:
                text = "(%s) * %s" % (text, scale)
            if negate:
                text = "-(%s)" % text
            return text
        v = float(v) * (scale or 1)
        if negate:
            v = -v
        if kind == "angle":
            return "%s deg" % _r(v)
        if kind == "count":
            return int(round(v))
        return _r(v)

    def unique(self, name):
        base = name or "Feature"
        out, n = base, 2
        while out in self.used_names:
            out = "%s (%d)" % (base, n)
            n += 1
        self.used_names.add(out)
        return out

    def add(self, command, params, relation=False):
        if relation:
            self.relation_steps.append(len(self.commands))
        self.commands.append({"command": command, "params": {k: v for k, v in params.items() if v is not None}})

    def note(self, where, text):
        self.notes.append({"feature": where, "note": text})

    # ---- parameters ---------------------------------------------------

    def parameters(self):
        params = self.model.get("parameters", [])
        self.param_names = set()
        for p in params:
            # A parameter may only use the ones before it.
            expr = p.get("expression")
            if not self.usable(expr):
                unit = p.get("unit") or ""
                expr = ("%s %s" % (_r(p["value"]), unit)).strip()
                self.note(p["name"], "its expression names something the script does not define; exported as the value %s" % expr)
            step = {"name": p["name"], "expression": expr}
            if (p.get("unit") or "") == "":
                step["unit"] = ""
            if p.get("comment"):
                step["comment"] = p["comment"]
            self.add("parameters.add", step)
            self.param_names.add(p["name"])

    # ---- sketches -----------------------------------------------------

    def plane(self, plane):
        origin = tuple(plane["origin"])
        x_dir, y_dir = tuple(plane["x_dir"]), tuple(plane["y_dir"])
        for name, (nx, ny) in NAMED_PLANES.items():
            if _close(x_dir, nx, 1e-9) and _close(y_dir, ny, 1e-9):
                normal = _cross(nx, ny)
                along = _dot(origin, normal)
                rest = [o - along * n for o, n in zip(origin, normal)]
                if _close(rest, (0, 0, 0), 1e-7):
                    return name, (None if abs(along) < 1e-9 else _r(along))
        return {"origin": _pt(origin), "x_dir": _pt(x_dir), "y_dir": _pt(y_dir)}, None

    def sketch(self, item):
        name = self.unique(item["name"])
        self.feature_names[item["name"]] = [name]
        plane, offset = self.plane(item["plane"])
        self.add("sketch.create", {"plane": plane, "offset": offset, "name": name})
        ids, counts, point_ref = {}, {}, {}
        if item.get("origin_point") is not None:
            point_ref[item["origin_point"]] = "origin"
        free_points = 0
        for ent in item.get("entities", []):
            kind = ent["kind"]
            construction = True if ent.get("construction") else None
            if kind == "point":
                free_points += 1
                pid = "fp%d" % free_points
                self.add("sketch.point", {"point": _pt(ent["at"]), "id": pid})
                point_ref.setdefault(ent.get("token"), pid)
                continue
            if kind not in CURVE_PREFIX:
                self.note(name, "a %s curve is not exported" % kind)
                continue
            counts[kind] = counts.get(kind, 0) + 1
            cid = "%s%d" % (CURVE_PREFIX[kind], counts[kind])
            ids[ent["key"]] = cid
            pts = ent.get("points", {})
            if kind == "line":
                self.add("sketch.line", {"points": [_pt(ent["start"]), _pt(ent["end"])],
                                         "construction": construction, "infer": False})
            elif kind == "circle":
                self.add("sketch.circle.center", {"center": _pt(ent["center"]), "radius": _r(ent["radius"]),
                                                  "construction": construction})
            elif kind == "arc":
                self.add("sketch.arc.center_point", {"center": _pt(ent["center"]), "start": _pt(ent["start"]),
                                                     "end": _pt(ent["end"]), "construction": construction})
            elif kind == "ellipse":
                self.add("sketch.ellipse", {"center": _pt(ent["center"]), "major": _pt(ent["major_end"]),
                                            "minor_radius": _r(ent["minor_radius"]), "axes": False})
                if construction:
                    self.add("sketch.construction", {"curves": [cid], "value": True})
            elif kind == "spline":
                exact = _clamped_nurbs(ent.get("nurbs"))
                if exact:
                    self.add("sketch.spline.control_knots", exact)
                elif ent.get("fit_points"):
                    self.add("sketch.spline.fit_point", {"points": [_pt(p) for p in ent["fit_points"]],
                                                         "periodic": True if ent.get("closed") else None})
                    self.note(name, "a spline is exported by its fit points: SolidCraft fits them its own way, "
                                    "so its shape may differ slightly")
                else:
                    self.note(name, "a spline could not be exported")
                    del ids[ent["key"]]
                    counts[kind] -= 1
                    continue
                if construction:
                    self.add("sketch.construction", {"curves": [cid], "value": True})
            for role in ("start", "end", "center"):
                if role in pts and kind in ("line", "circle", "arc"):
                    point_ref.setdefault(pts[role], "%s.%s" % (cid, role))
        self.sketch_ids[item["name"]] = ids
        if self.sketch_relations:
            self.relations(name, item, ids, point_ref)
        self.add("sketch.finish", {})

    def relations(self, name, item, ids, point_ref):
        def curve(key):
            return ids.get(key)

        def point(token):
            return point_ref.get(token)

        def ref(spec):
            if spec is None:
                return None
            if "curve" in spec:
                return curve(spec["curve"])
            return point(spec["point"])

        skipped = 0
        for c in item.get("constraints", []):
            kind = c["kind"]
            params = None
            if kind in ("horizontal", "vertical"):
                if "line" in c and curve(c["line"]):
                    params = {"line": curve(c["line"])}
                elif "points" in c and all(point(t) for t in c["points"]):
                    params = {"points": [point(t) for t in c["points"]]}
            elif kind in ("parallel", "perpendicular", "tangent", "equal", "concentric", "collinear"):
                a, b = ref(c["a"]), ref(c["b"])
                if a and b:
                    params = {"a": a, "b": b}
            elif kind == "coincident":
                a, b = ref(c["a"]), ref(c["b"])
                if a and b and a != b:
                    params = {"a": a, "b": b}
            elif kind == "midpoint":
                p, line = point(c["point"]), curve(c["line"])
                if p and line:
                    params = {"point": p, "line": line}
            elif kind == "symmetry":
                a, b, line = ref(c["a"]), ref(c["b"]), curve(c["line"])
                if a and b and line:
                    params = {"a": a, "b": b, "line": line}
            if params is None:
                skipped += 1
                continue
            self.add("sketch.constraint." + kind, params, relation=True)
        for d in item.get("dimensions", []):
            entities = [ref(e) for e in d["entities"]]
            if not all(entities):
                skipped += 1
                continue
            self.add("sketch.dimension", {"entities": entities, "type": d.get("type"),
                                          "value": self.value(d["value"]), "if_redundant": "driven"}, relation=True)
        if skipped:
            self.note(name, "%d constraints or dimensions refer to geometry that is not exported and were left out" % skipped)

    # ---- features -----------------------------------------------------

    def profiles(self, item, where):
        ids = self.sketch_ids.get(item.get("sketch"))
        if ids is None:
            self.note(where, "its profile's sketch was not exported")
            return None, None
        out = []
        for prof in item.get("profiles", []):
            curves = [ids.get(k) for k in prof["curves"]]
            if not all(curves):
                self.note(where, "a profile uses a curve that is not exported")
                return None, None
            out.append({"curves": curves})
        if not out:
            self.note(where, "it has no sketch profile")
            return None, None
        return self.feature_names[item["sketch"]][0], out

    def body_name(self, item):
        names = item.get("new_bodies") or []
        return names[0] if len(names) == 1 else None

    def extrude(self, item):
        where = item["name"]
        sketch, profiles = self.profiles(item, where)
        if profiles is None:
            return
        name = self.unique(where)
        self.feature_names[where] = [name]
        params = {"sketch": sketch, "profiles": profiles, "operation": item.get("operation", "new"),
                  "direction": item.get("direction", "positive")}
        if item.get("through_all"):
            params["through_all"] = True
        else:
            params["distance"] = self.value(item["distance"])
        if item.get("through_all2"):
            params["through_all2"] = True
        elif item.get("distance2"):
            params["distance2"] = self.value(item["distance2"])
        if item.get("taper") and abs(item["taper"]["v"]) > 1e-9:
            params["taper"] = self.value(item["taper"])
        if item.get("start_offset") and abs(item["start_offset"]["v"]) > 1e-9:
            params["start_offset"] = self.value(item["start_offset"])
        params["name"] = name
        if params["operation"] == "new":
            params["body_name"] = self.body_name(item)
        self.add("solid.extrude", params)

    def axis(self, axis, item):
        if axis["kind"] == "sketch_line":
            ids = self.sketch_ids.get(axis.get("sketch"), {})
            cid = ids.get(axis["key"])
            if cid and axis.get("sketch") == item.get("sketch"):
                return cid
            if cid:
                return {"sketch": self.feature_names[axis["sketch"]][0], "curve": cid}
        if "origin" in axis and "dir" in axis:
            origin, d = axis["origin"], axis["dir"]
            for letter, unit in (("X", (1, 0, 0)), ("Y", (0, 1, 0)), ("Z", (0, 0, 1))):
                if _close(d, unit, 1e-9) and _close(_cross(origin, unit), (0, 0, 0), 1e-7):
                    return letter
            return {"origin": _pt(origin), "dir": _pt(d)}
        return None

    def revolve(self, item):
        where = item["name"]
        sketch, profiles = self.profiles(item, where)
        if profiles is None:
            return
        axis = self.axis(item["axis"], item)
        if axis is None:
            self.note(where, "its axis could not be read; not exported")
            return
        name = self.unique(where)
        self.feature_names[where] = [name]
        params = {"sketch": sketch, "profiles": profiles, "axis": axis,
                  "operation": item.get("operation", "new")}
        angle = item.get("angle")
        if angle and abs(angle["v"] - 360.0) > 1e-9:
            params["angle"] = self.value(angle)
            if item.get("symmetric"):
                params["direction"] = "symmetric"
            else:
                self.note(where, "a part turn: check that it turns the same way as in Fusion")
        params["name"] = name
        if params["operation"] == "new":
            params["body_name"] = self.body_name(item)
        self.add("solid.revolve", params)

    def edge_sets(self, item, command, fill):
        where = item["name"]
        names = []
        for edge_set in item.get("sets", []):
            if not edge_set.get("edges"):
                continue
            name = self.unique(where)
            names.append(name)
            params = {"edges": [_pt(p) for p in edge_set["edges"]]}
            fill(params, edge_set)
            params["tangent_chain"] = bool(edge_set.get("tangent_chain", True))
            params["body"] = edge_set.get("body")
            params["name"] = name
            self.add(command, params)
        if item.get("skipped_sets"):
            self.note(where, "%d edge sets with a variable or chord radius were left out" % item["skipped_sets"])
        if names:
            self.feature_names[where] = names
        else:
            self.note(where, "no edges could be read; not exported")

    def fillet(self, item):
        def fill(params, s):
            params["radius"] = self.value(s["radius"])
        self.edge_sets(item, "solid.fillet", fill)

    def chamfer(self, item):
        def fill(params, s):
            params["distance"] = self.value(s["distance"])
            if s.get("distance2"):
                params["distance2"] = self.value(s["distance2"])
            if s.get("angle"):
                params["angle"] = self.value(s["angle"])
        self.edge_sets(item, "solid.chamfer", fill)

    def shell(self, item):
        name = self.unique(item["name"])
        self.feature_names[item["name"]] = [name]
        inside, outside = item.get("inside"), item.get("outside")
        if inside and outside:
            self.note(name, "it has an inside and an outside thickness; only the inside one is exported")
        thickness, direction = (inside, "inside") if inside else (outside, "outside")
        self.add("solid.shell", {"faces": [_pt(p) for p in item.get("faces", [])],
                                 "thickness": self.value(thickness), "direction": direction,
                                 "tangent_chain": True if item.get("tangent_chain") else None,
                                 "body": item.get("body"), "name": name})

    def combine(self, item):
        name = self.unique(item["name"])
        self.feature_names[item["name"]] = [name]
        self.add("solid.combine", {"target": item["target"], "tools": item["tools"],
                                   "operation": item.get("operation", "join"),
                                   "keep_tools": True if item.get("keep_tools") else None, "name": name})

    def sources(self, item, where):
        if item.get("bodies"):
            return {"bodies": item["bodies"]}
        names = []
        for f in item.get("features", []):
            if f not in self.feature_names:
                self.note(where, "it copies %s, which was not exported; not exported" % f)
                return None
            names.extend(self.feature_names[f])
        if not names:
            self.note(where, "it copies faces or components, which is not exported yet")
            return None
        return {"features": names}

    def mirror(self, item):
        where = item["name"]
        params = self.sources(item, where)
        if params is None:
            return
        plane = item["plane"]
        named = None
        for letter, normal in (("XY", (0, 0, 1)), ("XZ", (0, 1, 0)), ("YZ", (1, 0, 0))):
            n = plane["normal"]
            if (_close(n, normal, 1e-9) or _close([-c for c in n], normal, 1e-9)) and abs(_dot(plane["origin"], normal)) < 1e-7:
                named = letter
        params["plane"] = named or {"origin": _pt(plane["origin"]), "normal": _pt(plane["normal"])}
        if item.get("combine"):
            params["combine"] = True
        name = self.unique(where)
        self.feature_names[where] = [name]
        params["name"] = name
        self.add("solid.mirror", params)

    def pattern_circular(self, item):
        where = item["name"]
        params = self.sources(item, where)
        if params is None:
            return
        axis = self.axis(item["axis"], item)
        if axis is None:
            self.note(where, "its axis could not be read; not exported")
            return
        params.update({"axis": axis, "count": self.value(item["count"])})
        angle = item.get("angle")
        if angle and abs(abs(angle["v"]) - 360.0) > 1e-9:
            params["angle"] = self.value(angle)
            if item.get("symmetric"):
                params["alignment"] = "center"
            self.note(where, "a part-turn pattern: check that it runs the same way as in Fusion")
        name = self.unique(where)
        self.feature_names[where] = [name]
        params["name"] = name
        self.add("solid.pattern.circular", params)

    def pattern_rectangular(self, item):
        where = item["name"]
        params = self.sources(item, where)
        if params is None:
            return
        for n in ("1", "2"):
            d = item.get("dir" + n)
            if not d:
                continue
            dist = item["distance" + n]
            flip = dist["v"] < 0
            params["dir" + n] = _pt([-c for c in d] if flip else d)
            params["count" + n] = self.value(item["count" + n])
            key = "extent" if item.get("extent") else "spacing"
            params[key + n] = self.value(dist, negate=flip)
            if item.get("extent"):
                params["distance" + n] = "count_extent"
            if item.get("symmetric" + n):
                params["alignment" if n == "1" else "alignment2"] = "center"
        name = self.unique(where)
        self.feature_names[where] = [name]
        params["name"] = name
        self.add("solid.pattern.rectangular", params)

    def hole(self, item):
        where = item["name"]
        names = []
        for position in item.get("positions", []):
            name = self.unique(where)
            names.append(name)
            params = {"position": _pt(position), "direction": _pt(item["direction"]),
                      "diameter": self.value(item["diameter"]), "type": item.get("hole_type", "simple")}
            if item.get("depth"):
                params["depth"] = self.value(item["depth"])
            if params["type"] == "counterbore":
                params["cb_diameter"] = self.value(item["cb_diameter"])
                params["cb_depth"] = self.value(item["cb_depth"])
            if params["type"] == "countersink":
                params["cs_diameter"] = self.value(item["cs_diameter"])
                params["cs_angle"] = self.value(item["cs_angle"])
            if item.get("tip_angle") and item.get("depth"):
                params["tip_angle"] = self.value(item["tip_angle"])
            params["name"] = name
            self.add("solid.hole", params)
        if names:
            self.feature_names[where] = names
        else:
            self.note(where, "its position could not be read; not exported")

    # ---- whole design -------------------------------------------------

    def run(self):
        self.parameters()
        handlers = {
            "sketch": self.sketch, "extrude": self.extrude, "revolve": self.revolve,
            "fillet": self.fillet, "chamfer": self.chamfer, "shell": self.shell,
            "combine": self.combine, "mirror": self.mirror,
            "pattern_circular": self.pattern_circular, "pattern_rectangular": self.pattern_rectangular,
            "hole": self.hole,
        }
        for item in self.model.get("timeline", []):
            kind = item.get("type")
            if kind == "unsupported":
                self.note(item.get("name", "?"), "%s: %s" % (item.get("fusion_type", "feature"),
                                                            item.get("reason", "not exported yet")))
                continue
            try:
                handlers[kind](item)
            except Exception as exc:  # one bad feature must not lose the rest
                self.note(item.get("name", "?"), "could not be written (%s: %s)" % (type(exc).__name__, exc))
        return {"commands": self.commands}


def emit(model, sketch_relations=True):
    """Returns (script, report). The report lists what was left out, which
    steps are sketch constraints and dimensions, and what Fusion measured."""
    e = Emitter(model, sketch_relations)
    script = e.run()
    report = {
        "source": model.get("source", {}),
        "steps": len(script["commands"]),
        "notes": e.notes,
        "warnings": model.get("warnings", []),
        "relation_steps": e.relation_steps,
        "expected_bodies": model.get("bodies", []),
    }
    return script, report
