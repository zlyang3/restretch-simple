# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = dict(
    name="Restretch Simple",
    author="zlyang3",
    version=(0, 1, 0),
    blender=(3, 6, 0),
    category="Object",
    location="Object > Restretch Simple",
)
import bpy, blf, gpu, re, numpy as np
from mathutils import Vector
from bpy_extras.view3d_utils import location_3d_to_region_2d as project
from gpu_extras.batch import batch_for_shader


def mapped(x, bands, length, target, pin):
    total = sum(b - a for a, b in bands)
    return x + (target - length) * (
        sum(np.clip(x - a, 0, b - a) for a, b in bands) / total - pin
    )


def simple_quad(mesh, face):
    """A convex planar quad with affine UVs can be retriangulated freely."""
    if len(face.vertices) != 4 or len(mesh.color_attributes):
        return False
    a, b, c, d = (mesh.vertices[i].co for i in face.vertices)
    u, v, q = b - a, d - a, c - a
    n = u.cross(v)
    if not n.length or abs(n.dot(q)) > 1e-7 * n.length * max(u.length, v.length):
        return False
    x = q.cross(v).dot(n) / n.length_squared
    y = u.cross(q).dot(n) / n.length_squared
    if min(x, y, x + y - 1) <= 1e-6:
        return False
    for layer in mesh.uv_layers:
        A, B, C, D = (layer.data[i].uv for i in face.loop_indices)
        if (A + x * (B - A) + y * (D - A) - C).length > 5e-7:
            return False
    return True


def support_mesh(src, matrix, planes):
    """Build from the untouched base mesh. Plane equations are in world space."""
    import bmesh

    bm = bmesh.new()
    out = None
    try:
        bm.from_mesh(src)
        bm.verts.ensure_lookup_table()
        verts = list(bm.verts)
        local = []
        coords = np.empty(len(verts) * 3, np.float32)
        src.vertices.foreach_get("co", coords)
        coords = coords.reshape(-1, 3).astype(float)
        indices = np.empty(len(src.loops), np.int32)
        starts = np.empty(len(src.polygons), np.int32)
        src.loops.foreach_get("vertex_index", indices)
        src.polygons.foreach_get("loop_start", starts)
        crossing = np.zeros(len(starts), bool)
        # Parallel planes share the same vertex projections and face extents.
        previous = None
        for normal, limit in planes:
            n = matrix.to_3x3().transposed() @ Vector(normal)
            h = (limit - Vector(normal).dot(matrix.translation)) / n.length
            n.normalize()
            if tuple(n) != previous:
                previous = tuple(n)
                projection = coords @ np.asarray(n)
                eps = max(1e-9, float(np.ptp(projection)) * 1e-7)
                corners = projection[indices]
                low = np.minimum.reduceat(corners, starts)
                high = np.maximum.reduceat(corners, starts)
            local.append((n, h, eps))
            crossing |= (low < h - eps) & (high > h + eps)
        affected = {
            int(i)
            for i in np.flatnonzero(crossing)
            if not simple_quad(src, src.polygons[int(i)])
        }
        # Keep the source interpolation on each affected face, including UV seams.
        src.calc_loop_triangles()
        marker = bm.edges.layers.int.new("_rs_preview_edge")
        for edge in bm.edges:
            edge[marker] = 1
        seen = set()
        for tri in src.loop_triangles:
            if tri.polygon_index not in affected:
                continue
            for key in tri.edge_keys:
                pair = (tri.polygon_index, key)
                if pair in seen:
                    a, b = (verts[i] for i in key)
                    if bm.edges.get((a, b)) is None:
                        bmesh.ops.connect_verts(bm, verts=[a, b])
                    if bm.edges.get((a, b)) is None:
                        raise ValueError("Cannot preserve source face triangulation")
                    bm.edges.get((a, b))[marker] = 2
                seen.add(pair)
        for n, h, eps in local:
            bmesh.ops.bisect_plane(
                bm,
                geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                plane_co=n * h,
                plane_no=n,
                dist=eps,
            )
        bm.normal_update()
        bm.verts.index_update()
        lines = [
            (edge.verts[0].index, edge.verts[1].index, edge[marker])
            for edge in bm.edges
            if edge[marker] != 1
        ]
        bm.edges.layers.int.remove(marker)
        out = src.copy()
        bm.to_mesh(out)
        out.update()
        xyz = np.empty(len(out.vertices) * 3, np.float32)
        out.vertices.foreach_get("co", xyz)
        world = xyz.reshape(-1, 3) @ np.array(matrix.to_3x3()).T + np.array(
            matrix.translation
        )
        return out, world, lines
    except Exception:
        if out is not None:
            bpy.data.meshes.remove(out)
        raise
    finally:
        bm.free()


class SimpleStretch(bpy.types.Operator):
    bl_idname = "object.restretch_simple"
    bl_label = "Restretch Simple"
    bl_options = {"REGISTER", "UNDO", "BLOCKING"}

    def invoke(self, c, e):
        objs = c.selected_objects
        if (
            c.area.type != "VIEW_3D"
            or c.region.type != "WINDOW"
            or c.mode != "OBJECT"
            or not objs
            or any(
                o.type != "MESH"
                or o.parent
                or o.children
                or o.constraints
                or o.library
                or o.data.shape_keys
                or not len(o.data.vertices)
                or abs(o.matrix_world.determinant()) < 1e-12
                for o in objs
            )
        ):
            self.report(
                {"WARNING"},
                "Select independent editable meshes without parenting, constraints or shape keys in Object Mode",
            )
            return {"CANCELLED"}
        self.area = c.area
        self.r = c.region
        self.rv = c.region_data
        self.unit = c.scene.unit_settings.scale_length
        self.items = []
        for o in objs:
            data = o.data
            m = o.matrix_world.copy()
            v = np.empty(len(data.vertices) * 3, np.float32)
            data.vertices.foreach_get("co", v)
            w = v.reshape(-1, 3) @ np.array(m)[:3, :3].T + np.array(m.translation)
            self.items.append((o, data, m, w, o.location.copy()))
        self.lo = np.min([w.min(0) for _, _, _, w, _ in self.items], 0)
        self.hi = np.max([w.max(0) for _, _, _, w, _ in self.items], 0)
        self.axis = int(np.argmax(self.hi - self.lo))
        self.pin = 0.0
        self.drag = None
        self.entry = None
        self.note = ""
        self.states = []
        self.focus = 0
        self.cache = {}
        self.snap = True
        self.reset()
        if self.length < 1e-6:
            return {"CANCELLED"}
        self.token = bpy.types.SpaceView3D.draw_handler_add(
            self.overlay, (), "WINDOW", "POST_PIXEL"
        )
        self.area.tag_redraw()
        c.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def reset(self):
        self.length = float(self.hi[self.axis] - self.lo[self.axis])
        self.target = self.length
        self.bands = [(0.32 * self.length, 0.68 * self.length)]
        self.focus = 0

    def state(self):
        return self.axis, self.pin, self.target, list(self.bands), self.focus

    def restore(self, v):
        self.axis, self.pin, self.target, self.bands, self.focus = v
        self.length = float(self.hi[self.axis] - self.lo[self.axis])
        self.update()

    def f(self, x):
        return mapped(x, self.bands, self.length, self.target, self.pin)

    def update(self):
        total = sum(b - a for a, b in self.bands)
        minimum = self.length - total + max(1e-7, total * 0.001)
        if self.target < minimum:
            self.target = minimum
            self.note = "Minimum reached. Widen the stretch bands to shrink further."
        k = self.axis
        for o, d, m, w, loc in self.items:
            key = (k, self.bands[0])
            if self.target == self.length:
                old = o.data
                o.data = d
                o.location = loc
                if old != d and not old.users:
                    bpy.data.meshes.remove(old)
                self.cache.pop(o, None)
                continue
            if self.cache.get(o, (None,))[0] != key:
                normal = Vector((0, 0, 0))
                normal[k] = 1
                planes = [(normal, self.lo[k] + x) for x in self.bands[0]]
                mesh, coords, _ = support_mesh(d, m, planes)
                old = o.data
                o.data = mesh
                if old != d and not old.users:
                    bpy.data.meshes.remove(old)
                self.cache[o] = key, coords
            w = self.cache[o][1]
            v = w.copy()
            v[:, k] = self.lo[k] + self.f(w[:, k] - self.lo[k])
            shift = Vector((0, 0, 0))
            shift[k] = float(
                self.lo[k] + self.f(m.translation[k] - self.lo[k]) - m.translation[k]
            )
            o.location = loc + shift
            v = (v - np.array(m.translation + shift)) @ np.array(
                m.to_3x3().inverted()
            ).T
            o.data.vertices.foreach_set(
                "co", np.ascontiguousarray(v, np.float32).ravel()
            )
            o.data.update()
        self.area.tag_redraw()

    def finish(self, commit):
        if self.token is None:
            return
        bpy.types.SpaceView3D.draw_handler_remove(self.token, "WINDOW")
        self.token = None
        for o, d, m, w, loc in self.items:
            tmp = o.data
            if not commit or abs(self.target - self.length) < 1e-9:
                o.data = d
                o.location = loc
                if not tmp.users:
                    bpy.data.meshes.remove(tmp)
        self.area.tag_redraw()

    def cancel(self, c):
        self.finish(False)

    def point(self, x):
        p = (self.lo + self.hi) / 2
        p[self.axis] = self.lo[self.axis] + self.f(x)
        return Vector(p)

    def screen(self, p):
        return project(self.r, self.rv, p)

    def handles(self):
        for i, (a, b) in enumerate(self.bands):
            for j, x in enumerate((a, b)):
                yield (i, j), self.screen(self.point(x))
        for j, x in enumerate((0, self.length)):
            yield (-1, j), self.screen(self.point(x))

    def overlay(self):
        if bpy.context.region != self.r:
            return
        shader = gpu.shader.from_builtin(
            "2D_UNIFORM_COLOR" if bpy.app.version < (4, 0, 0) else "UNIFORM_COLOR"
        )
        old = gpu.state.blend_get()
        cyan = (0.16, 0.95, 0.83, 1)
        gold = (1, 0.67, 0.16, 1)
        white = (0.96, 0.98, 1, 1)
        dark = (0.025, 0.045, 0.065, 0.96)

        def poly(pts, col, mode="TRI_FAN"):
            if any(p is None for p in pts):
                return
            gpu.state.blend_set("ALPHA")
            shader.bind()
            shader.uniform_float("color", col)
            batch_for_shader(shader, mode, {"pos": pts}).draw(shader)

        def box(x, y, w, h, col):
            poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], col)

        def label(x, y, t, col=white):
            if bpy.app.version < (4, 0, 0):
                blf.size(0, 15, 72)
            else:
                blf.size(0, 15)
            blf.position(0, x, y, 0)
            blf.color(0, *col)
            blf.draw(0, t)

        try:
            k = self.axis
            u, v = (k + 1) % 3, (k + 2) % 3

            def plane(x):
                p = self.point(x)
                out = []
                for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
                    q = p.copy()
                    for t, h in [(u, a), (v, b)]:
                        q[t] += h * max(
                            (self.hi[t] - self.lo[t]) * 0.56, self.length * 0.055
                        )
                    out.append(self.screen(q))
                return out

            self.segments = []
            for i, (a, b) in enumerate(self.bands):
                l, h = plane(a), plane(b)
                col = cyan if i == self.focus else (0.47, 0.75, 0.92, 1)
                for side, ring in enumerate((l, h)):
                    if all(p is not None for p in ring):
                        self.segments.extend(
                            (p, q, (i, side)) for p, q in zip(ring, ring[1:] + ring[:1])
                        )
                    poly(ring, (*col[:3], 0.14))
                    poly(ring + ring[:1], col, "LINE_STRIP")
                for j in range(4):
                    t = (j + 1) % 4
                    poly([l[j], l[t], h[t], h[j]], (*col[:3], 0.045))
                poly(
                    [self.screen(self.point(a)), self.screen(self.point(b))],
                    cyan,
                    "LINES",
                )
            for (i, j), q in self.handles():
                if q is None:
                    continue
                x, y = q
                box(x - 10, y - 10, 20, 20, dark)
                box(x - 7, y - 7, 14, 14, gold if i < 0 else cyan)
            y = 28
            x, w = self.bar()
            box(x - 14, y, w + 28, 124, dark)
            label(
                x,
                y + 98,
                f"RESTRETCH SIMPLE    {'XYZ'[k]}    {self.length:.4g} > {self.target:.5g} BU    Pin {['Min','Center','Max'][int(self.pin*2)]}    S Snap {'ON' if self.snap else 'OFF'}",
                gold,
            )
            a, b = [x + w * z / self.length for z in self.bands[0]]
            box(x, y + 64, w, 18, (0.24, 0.29, 0.35, 1))
            box(a, y + 64, b - a, 18, (0.06, 0.45, 0.44, 1))
            for z in (a, b):
                box(z - 3, y + 60, 6, 26, cyan)
            label(
                x,
                y + 36,
                "Drag gold ends to resize   /   cyan limits to protect ends   /   XYZ axis   /   P pin",
                cyan,
            )
            label(
                x,
                y + 8,
                ("Target length: " + self.entry + "|   Enter to set   Esc to discard")
                if self.entry is not None
                else self.note
                or "N length (BU, mm, cm, m)     Ctrl Z undo     Enter apply     Esc cancel",
            )
        finally:
            gpu.state.blend_set(old)

    def bar(self):
        width = min(680, max(80, self.r.width - 80))
        return (self.r.width - width) / 2, width

    def snapped(self, x, scale):
        if self.snap:
            best = x
            dist = 9 * scale
            for _, _, _, w, _ in self.items:
                values = w[:, self.axis] - self.lo[self.axis]
                near = values[np.argmin(abs(values - x))]
                if abs(near - x) < dist:
                    best, dist = near, abs(near - x)
            return best
        return x

    def modal(self, c, e):
        try:
            return self.handle(c, e)
        except Exception as exc:
            self.finish(False)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

    def handle(self, c, e):
        t = e.type
        press = e.value == "PRESS"
        q = Vector((e.mouse_region_x, e.mouse_region_y))
        self.area.tag_redraw()
        if self.entry is not None:
            if not press:
                return {"RUNNING_MODAL"}
            if t in ("ESC", "RIGHTMOUSE"):
                self.entry = None
            elif t in ("RET", "NUMPAD_ENTER"):
                m = re.fullmatch(r"(\d*\.?\d+)(mm|cm|m|bu)?", self.entry)
                if m:
                    x = (
                        float(m[1])
                        * {
                            None: 1,
                            "bu": 1,
                            "mm": 0.001 / self.unit,
                            "cm": 0.01 / self.unit,
                            "m": 1 / self.unit,
                        }[m[2]]
                    )
                    if 0 < x < 1e9:
                        self.states.append(self.state())
                        self.target = x
                        self.entry = None
                        self.note = ""
                        self.update()
                if self.entry is not None:
                    self.report({"WARNING"}, "Enter a positive length, e.g. 180cm")
            elif t == "BACK_SPACE":
                self.entry = self.entry[:-1]
            elif e.unicode and e.unicode.lower() in "0123456789.,mbuc":
                self.entry += e.unicode.lower().replace(",", ".")
            return {"RUNNING_MODAL"}
        if (
            t
            in (
                "MIDDLEMOUSE",
                "WHEELUPMOUSE",
                "WHEELDOWNMOUSE",
                "TRACKPADPAN",
                "TRACKPADZOOM",
            )
            and not self.drag
        ):
            return {"PASS_THROUGH"}
        if self.drag:
            key, start, axis, base = self.drag
            i, j = key
            if t == "LEFTMOUSE" and e.value == "RELEASE":
                self.states.append(base)
                self.drag = None
            elif press and t in ("ESC", "RIGHTMOUSE"):
                self.restore(base)
                self.drag = None
            elif t == "MOUSEMOVE":
                dx = (
                    (q - start).dot(axis)
                    if axis is not None
                    else (q.x - start.x) * self.length / self.bar()[1]
                )
                self.note = ""
                if i < 0:
                    self.pin = 0.5 if base[1] == 0.5 else 1 - j
                    self.target = base[2] + dx / (j - self.pin)
                else:
                    # Protected ends translate rigidly. Each boundary moves
                    # one source unit per displayed unit at fixed target length.
                    a, b = base[3][0]
                    limit = max(self.length * 0.002, (self.length - base[2]) / 0.999)
                    x0 = (a, b)[j] + dx
                    x0 = self.snapped(
                        x0,
                        axis.length
                        if axis is not None
                        else self.length / self.bar()[1],
                    )
                    self.bands[i] = (
                        (a, min(self.length, max(a + limit, x0)))
                        if j
                        else (max(0, min(b - limit, x0)), b)
                    )
                self.update()
            return {"RUNNING_MODAL"}
        if not press:
            return {"RUNNING_MODAL"}
        self.note = ""
        if t in ("ESC", "RIGHTMOUSE"):
            self.finish(False)
            return {"CANCELLED"}
        if t in ("RET", "NUMPAD_ENTER"):
            self.finish(True)
            return {"FINISHED"}
        if t == "LEFTMOUSE":
            left, width = self.bar()
            if abs(q.y - 101) < 17 and left - 10 <= q.x <= left + width + 10:
                x = (q.x - left) * self.length / width
                j = int(x > sum(self.bands[0]) / 2)
                self.drag = ((0, j), q, None, self.state())
                return {"RUNNING_MODAL"}
            hits = [
                ((q - p).length, key)
                for key, p in self.handles()
                if p is not None and (q - p).length < 18
            ]
            if not hits:
                for a, b, key in getattr(self, "segments", []):
                    d = b - a
                    t = max(0, min(1, (q - a).dot(d) / max(d.length_squared, 1e-9)))
                    distance = (q - a - t * d).length
                    if distance < 9:
                        hits.append((distance, key))
            if hits:
                key = min(hits)[1]
                a = self.screen(self.point(0))
                b = self.screen(self.point(self.length))
                if a is not None and b is not None and (b - a).length > 8:
                    if key[0] >= 0:
                        self.focus = key[0]
                    self.drag = (
                        key,
                        q,
                        (b - a) * self.target / (b - a).length_squared,
                        self.state(),
                    )
            return {"RUNNING_MODAL"}
        if t == "Z" and e.ctrl:
            if self.states:
                self.restore(self.states.pop())
        elif (
            t in ("X", "Y", "Z")
            and self.hi["XYZ".index(t)] - self.lo["XYZ".index(t)] > 1e-6
        ):
            if self.axis == "XYZ".index(t):
                return {"RUNNING_MODAL"}
            self.states.append(self.state())
            self.axis = "XYZ".index(t)
            self.reset()
            self.update()
        elif t == "N":
            self.entry = ""
        elif t == "P":
            self.states.append(self.state())
            self.pin = {0: 0.5, 0.5: 1, 1: 0}[self.pin]
            self.update()
        elif t == "S":
            self.snap = not self.snap
        return {"RUNNING_MODAL"}


def menu(self, c):
    self.layout.operator(SimpleStretch.bl_idname)


def register():
    bpy.utils.register_class(SimpleStretch)
    bpy.types.VIEW3D_MT_object.append(menu)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(menu)
    bpy.utils.unregister_class(SimpleStretch)
