import bpy, sys, traceback, os
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "dist/Restretch-Simple-0.1.0.zip"))
import restretch_simple as m

if "--full" in sys.argv:
    sys.path.insert(0, str(Path(sys.argv[-1]).resolve()))
    import restretch

    restretch.register()
m.register()
active = []
old = m.SimpleStretch.modal


def track(self, c, e):
    active[:] = [self]
    return old(self, c, e)


m.SimpleStretch.modal = track


def run():
    c = bpy.context
    a = next(a for a in c.screen.areas if a.type == "VIEW_3D")
    r = next(r for r in a.regions if r.type == "WINDOW")

    def key(t, unicode="", x=400, y=300, value="PRESS"):
        c.window.event_simulate(
            type=t,
            value=value,
            x=r.x + int(x),
            y=r.y + int(y),
            **(dict(unicode=unicode) if unicode else {})
        )

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    for x, z, w, h in [
        (0, 0.45, 1.2, 0.1),
        (0, -0.45, 1.2, 0.1),
        (-0.55, 0, 0.1, 0.8),
        (0.55, 0, 0.1, 0.8),
        (0, 0, 1, 0.8),
    ]:
        bpy.ops.mesh.primitive_cube_add(location=(x, 0, z))
        o = c.object
        o.dimensions = (w, 0.1 if z or x else 0.025, h)
        o.color = (0.84, 0.42, 0.12, 1) if z or x else (0.1, 0.44, 0.6, 1)
    bpy.ops.object.select_all(action="SELECT")
    a.spaces.active.shading.color_type = "OBJECT"
    a.spaces.active.overlay.show_overlays = False
    with c.temp_override(area=a, region=r):
        bpy.ops.view3d.view_axis(type="FRONT")
        bpy.ops.view3d.view_selected(use_all_regions=False)
    yield
    yield
    a.spaces.active.region_3d.view_distance *= 1.65
    if "--capture" in sys.argv:
        bpy.ops.wm.save_as_mainfile(filepath=str(root / "Window.blend"))
    orig = [(o, o.data, o.location.copy()) for o in c.selected_objects]

    def start():
        with c.temp_override(area=a, region=r):
            assert bpy.ops.object.restretch_simple("INVOKE_DEFAULT") == {
                "RUNNING_MODAL"
            }

    start()
    yield
    key("P")
    yield
    s = active[0]
    assert s.pin == 0.5
    left, w = s.bar()
    key("LEFTMOUSE", x=left + 0.32 * w, y=101)
    yield
    key("MOUSEMOVE", x=left + w / 12 + 2, y=101, value="NOTHING")
    yield
    key("LEFTMOUSE", x=left + w / 12 + 2, y=101, value="RELEASE")
    yield
    assert abs(s.bands[0][0] - 0.1) < 1e-5, s.bands
    for i in range(13):
        key("N")
        yield
        for ch in str(120 + i * 5) + "cm":
            key(
                dict(
                    zip(
                        "0123456789",
                        "ZERO ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE".split(),
                    )
                ).get(ch, ch.upper()),
                ch,
            )
            yield
        key("RET")
        yield
        assert abs(s.target - (1.2 + i * 0.05)) < 1e-5, s.target
        if "--capture" in sys.argv:
            bpy.ops.screen.screenshot(filepath=str(root / "dist" / ("%02d.png" % i)))
    assert all(abs(o.dimensions.x - 0.1) < 1e-5 for o, d, l in orig if abs(l.x) > 0.5)
    assert all(len(o.data.vertices) > 8 for o, d, l in orig if abs(l.z) > 0.4)
    key("ESC")
    yield
    assert all(o.data == d and (o.location - l).length < 1e-6 for o, d, l in orig)
    start()
    yield
    for t, u in [("N", ""), ("TWO", "2"), ("RET", ""), ("RET", "")]:
        key(t, u)
        yield
    assert max(o.dimensions.x for o, d, l in orig) > 1.99
    print("PASS", bpy.app.version, flush=True)


it = run()


def tick():
    try:
        next(it)
        return 0.12
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1)
