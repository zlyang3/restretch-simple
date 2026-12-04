# Restretch Simple

[Download install ZIP](https://github.com/zlyang3/restretch-simple/releases/download/v0.1.0/Restretch-Simple-0.1.0.zip)

[中文说明](docs/README.zh-CN.md)

Resize a model along one world axis. Move two boundaries to choose what stretches. Everything outside them keeps its width along that axis.

![Window growing from 120 to 180 cm in Blender](docs/window.gif)

## Try it

1. Download the install ZIP from Releases, or run `python build.py` in this folder. Install the ZIP in dist without extracting it. In Blender Preferences use Add-ons → Install (3.6) or Install from Disk (4.2+). Enable Restretch Simple.
2. Open [Window.blend](Window.blend). Select all five mesh parts in Object Mode. In the viewport press F3 and search for Restretch Simple.
3. Drag either cyan boundary in the viewport or on the bottom strip. Keep both uprights outside the stretch zone. S toggles snapping to projected vertex positions.
4. Press P once for a centered resize. Press N, type 180cm and press Enter to preview. Both uprights stay 10 cm wide.
5. Press Enter again to apply, or Esc to cancel.

Gold handles resize from the opposite end unless centered. P cycles Min, Center and Max for numeric input. Bare numbers use Blender units. Ctrl Z steps back during preview. Changing X/Y/Z resets the preview to the original geometry on the new axis. Apply before starting another axis.

## Scope

Use independent static meshes. The tool edits mesh copies and adds cuts where faces cross the boundaries. Shared meshes become independent on apply. Check UVs and modifiers afterwards. Parents, constraints and shape keys are unsupported. Shrinking stops before the stretch zone collapses.

| Workflow | Simple | Restretch |
|---|---|---|
| One zone, multiple meshes, precise size, automatic cuts | Yes | Yes |
| Weighted zones, rigid parts, combined axes | — | Yes |
| Fit openings, reusable masters, circular arcs | — | Yes |

GPL-3.0-or-later. The animation combines scripted Blender previews.

## Developer test

Run `blender --factory-startup --enable-event-simulate -P test_ui.py` after building. Use a fresh process. The test replaces the scene and quits Blender. Look for PASS in stdout.
