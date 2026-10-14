---
layout: default
---

[VM comparisons](viewer/) · [Source](https://github.com/flaviut/qt-wayland-transparency)

Evidence: [KWin](evidence/kwin/manifest.txt) · [GNOME](evidence/gnome/manifest.txt) · [FreeCAD](evidence/freecad/manifest.txt)

# QTBUG-132197 change summary

The widget reproduction fails under KWin with stock Qt and passes with
[opaque-composition.patch](https://github.com/flaviut/qt-wayland-transparency/blob/main/opaque-composition.patch). GNOME remains unchanged.

## Cause and fix

Qt copies `QOpenGLWidget` texture alpha into an opaque top-level buffer.
Wayland EGL can allocate an alpha channel for decoration support even with
server decorations. Clearing alpha to one is insufficient: the subsequent
widget copy overwrites it.

KWin's sources use advertised opacity for occlusion but buffer alpha for
blending. This is consistent with retained-frame accumulation in the captures.
Mutter paints opaque regions without destination blending, consistent with
GNOME's unaffected output. Runtime compositor branches were not instrumented.

Historical changes explain the patch boundary:

| Qt commit | Implementation | Remaining gap |
| --- | --- | --- |
| `5621a7c5014` | Clear alpha; mask blended writes | Initial widget copy remains unprotected |
| `b46ffbca0cf` | Use separate alpha blending | Restores translucency; leaves unblended copy unchanged |
| `f1fbd15105d` | Force opaque alpha during Wayland CSD blit | Server-decorated windows bypass that blit |

Proposed QtBase commit `9d1cf3075f7` preserves clear alpha with RGB-only writes
for opaque backingstores. Translucent targets retain RGBA writes. RGB blend
factors remain unchanged; opacity changes rebuild the cached pipelines.
The exported patch builds against Qt 6.11.2.

## Verified evidence

NixOS 26.05, nixpkgs `7993f34ee47e28a3d607a525aadc6c94b73be728`,
Qt 6.11.2, Mesa 26.1.8 llvmpipe. One Qt window, five-cycle rainbow wallpaper,
actual QEMU screenshots. References come from X11/Xwayland in the same VM.

| Compositor | Stock Wayland matches | Patched Wayland matches | Patched X11 matches |
| --- | ---: | ---: | ---: |
| KWin 6.7.5 | 20/30 | 30/30 | 30/30 |
| GNOME / Mutter 50.5 | 30/30 | 30/30 | 30/30 |

KWin fails all alpha-zero and alpha-half opaque frames. Its alpha-one,
widget-blending, and translucent controls pass. Every patched comparison has
zero RGB channel error. KWin's repeated alpha-half frame drifts by five
channel levels; patched and X11 repeats drift by zero.

`nix flake check path:.` passes all three suites. The matrix retains 256
application VM screenshots, three desktop screenshots, matching crops,
differences, pixel reports, protocol logs, status JSON, and sorted manifests.
See [PLAN.md](https://github.com/flaviut/qt-wayland-transparency/blob/main/PLAN.md) for commands.

## FreeCAD reproduction

FreeCAD 1.0.0 predates its alpha-clearing workaround
(`cb8c193408b82e208504f22fa75aa0a4609b00cb`, February 2025), which explicitly
references [issue #6177](https://github.com/FreeCAD/FreeCAD/issues/6177) and
QTBUG-132197. That workaround clears only viewport alpha to one after rendering.
The proposed Qt patch enforces opacity when composing the top-level window.

The VM opens the native Part Design sketch-plane selector with three visible
origin planes over its default gradient. Both variants use the same FreeCAD
binary; recorded process maps prove which QtGui library loaded.
Capture initial and repeated frames at
960×720, then widen to 1280×720 and repeat.

| FreeCAD / KWin | Frames matching X11 | Maximum RGB error |
| --- | ---: | ---: |
| Stock Wayland | 0/4 | 119 |
| Patched Wayland | 4/4 | 0 |
| Patched X11 | 4/4 | 0 |

Stock planes brighten, and the wider capture retains old plane edges.
Unchanged stock frames drift by four channel levels initially and zero when
wide; reference and patched repeats drift by zero. This demonstrates composed-buffer
ghosting; it does not establish the original camera-only monitor artifact.

`nix build path:.#viewer` produces `index.html`, `comparisons.json`, and only
full VM screenshots for display. Chromium verified all 64 comparison buttons:
128 images, matching geometry across toggles, seven scenario definitions, and
14 changed-frame indicators across three cases. Indicators compare viewport
pixels, excluding clocks and decorations. Scenario explanations appear under
their titles; frame descriptions appear in info-icon tooltips.

Unchanged cases are hidden by default; **Show unchanged cases** reveals them.
The six fixture cases remain: alpha endpoints, blend pipelines, and intentional
transparency each protect different behavior. Duplicate repeat captures were
removed; one redraw remains at each tested size.

Tan was only a contrast choice. Qt's default palette and FreeCAD's default
gradient reproduce the defect. Forced styles, custom parent painting, and
duplicate startup setup were removed. The patch retains the original blend
blocks; its earlier blend-switch refactor was unnecessary.

## Workaround and limits

Run the application through XWayland:

```sh
QT_QPA_PLATFORM=xcb your-app
```

This requires the XCB plugin and XWayland/X11. Disabling Wayland decorations
can avoid the alpha allocation but may remove the title bar; it is less reliable.

The composed-buffer regression is automated. Physical GPU, direct-scanout,
and monitor behavior still need hardware testing. Native `QOpenGLWindow`
bypasses this widget patch and needs separate coverage.
