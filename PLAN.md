# Wayland transparency regression plan

Prove QTBUG-132197 fails with stock Qt and passes with
[opaque-composition.patch](opaque-composition.patch). Keep intentional
transparency and RGB blending unchanged.

Use one Qt window over five cycles of the VM desktop's rainbow wallpaper.
Opaque windows use Qt's default background; translucent windows reveal the
wallpaper. A small frame marker synchronizes screenshots. The same fixture
runs throughout.

## Matrix

Pin NixOS 26.05 in `flake.lock`. Run KWin with server decorations and GNOME
with Qt client decorations. Require Wayland and software OpenGL; record the
renderer and negotiated surface format.

| Case | Purpose |
| --- | --- |
| Opaque, normal, alpha 0 / 0.5 / 1 | Prevent leaked alpha; preserve RGB |
| Opaque, always on top, alpha 0.5 | Preserve widget blending |
| Translucent, normal / always on top, alpha 0.5 | Preserve window transparency |

Capture each case initially and once unchanged. Then move the object,
return it, and resize the window.
Run stock X11, stock Wayland, patched Wayland, and patched X11 in each VM.
X11 uses Xwayland under the same compositor.

FreeCAD coverage uses its native Part Design sketch-plane selector: three
translucent origin planes in the production OpenGL viewport. Run FreeCAD 1.0.0
under KWin with the same four Qt/platform variants and its default gradient.
Capture the initial view, one unchanged frame, a wider window, and one unchanged
wide frame. Record the loaded Qt library paths to prove the variants use
different Qt builds.

## Evidence and gates

All screenshots come from QEMU. **The reference is an actual X11 render.**
No expected screenshot is synthesized. Crop the GL region from each actual
capture, compare matching frames, and save amplified differences. Allow at
most two eight-bit channel levels for blending-rounding differences.

Artifacts use matching paths beneath `evidence/`:

```text
x11/opaque-normal-half/repeat-left.vm.png
x11/opaque-normal-half/repeat-left.client.png
baseline/opaque-normal-half/repeat-left.vm.png
baseline/opaque-normal-half/repeat-left.diff.png
patched/opaque-normal-half/repeat-left.vm.png
patched/opaque-normal-half/repeat-left.diff.png
```

Each frame also has a pixel report and renderer/status JSON. `manifest.txt`
lists the files; `summary.json` lists verdicts. Decoration pixels remain in
full screenshots but are excluded from comparisons.

Stock KWin must differ from X11 for the alpha-0.5 regression. Its alpha-one
and transparency controls must match. GNOME is an unaffected control: stock
Wayland must match X11. Patched Wayland and patched X11 must
match the actual X11 reference in every case. Artifact builds retain failures;
separate checks enforce these gates and record `red-green.json`. Identical
repeated frames must stay stable in the reference and patched runs. Record
stock KWin's drift; accumulation can settle before the first screenshot.

FreeCAD must reproduce a stock Wayland difference from its actual X11 render.
Patched Wayland and patched X11 must match X11; repeated reference and patched
frames must remain stable at both widths. These gates cover the native selector,
not an application imitation of its translucent planes.

```sh
nix build path:.#kwin-artifacts -o result-kwin
nix build path:.#gnome-artifacts -o result-gnome
nix build path:.#freecad-artifacts -o result-freecad
nix flake check path:.
nix build path:.#viewer -o result-viewer
```

The viewer build includes all three artifact suites. Open
`result-viewer/index.html` to toggle aligned stock/patched VM snapshots.
Unchanged cases are hidden; select **Show unchanged cases** to reveal them.
Filled circles mark viewport differences above the channel tolerance; they
do not indicate pass/fail. Clocks and decorations are excluded from that
comparison. Read each suite's `evidence/red-green.json` for the verdict.

VMs cover the composition defect, not physical GPU, direct-scanout, or monitor
behavior. Native `QOpenGLWindow` remains outside this widget patch. XCB is the
application workaround verified by the X11 control.
