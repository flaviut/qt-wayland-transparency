---
layout: default
---

[VM comparisons](viewer/) · [Source](https://github.com/flaviut/qt-wayland-transparency)

Evidence: [KWin](evidence/kwin/manifest.txt) · [GNOME](evidence/gnome/manifest.txt) · [FreeCAD](evidence/freecad/manifest.txt)

# QTBUG-132197: opaque window alpha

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

Earlier Qt fixes leave gaps in opaque-window composition:

| Qt commit | Implementation | Remaining gap |
| --- | --- | --- |
| `5621a7c5014` | Clear alpha; mask blended writes | Initial widget copy remains unprotected |
| `b46ffbca0cf` | Use separate alpha blending | Restores translucency; leaves unblended copy unchanged |
| `f1fbd15105d` | Force opaque alpha during Wayland CSD blit | Server-decorated windows bypass that blit |

The patch preserves clear alpha by masking alpha writes on unblended draws
into opaque backingstores. Blended draws still add to destination alpha, so
opaque alpha stays at one. Translucent targets retain RGBA writes.

## Verified evidence

NixOS 26.05, nixpkgs `7993f34ee47e28a3d607a525aadc6c94b73be728`,
Qt 6.11.2 with the patch from Qt commit `40adcd883ae`, and Mesa 26.1.8
llvmpipe. Comparisons use the OpenGL viewport cropped from the final VM
display, excluding desktop clocks and decorations.
References are actual X11/Xwayland captures in the same VM.

| Compositor | Stock Wayland matches | Patched Wayland matches | Patched X11 matches |
| --- | ---: | ---: | ---: |
| KWin 6.6.6 | 20/30 | 30/30 | 30/30 |
| GNOME / Mutter 50.5 | 30/30 | 30/30 | 30/30 |

KWin fails all alpha-zero and alpha-half opaque frames. Its alpha-one,
widget-blending, and translucent controls pass. Every patched comparison has
zero RGB channel error. KWin's repeated alpha-half frame drifts by ten
channel levels; patched and X11 repeats drift by zero.

## FreeCAD reproduction

FreeCAD 1.0.0 predates its alpha-clearing workaround
(`cb8c193408b82e208504f22fa75aa0a4609b00cb`, February 2025), which explicitly
references [issue #6177](https://github.com/FreeCAD/FreeCAD/issues/6177) and
QTBUG-132197. That workaround clears only viewport alpha to one after rendering.
The proposed Qt patch enforces opacity when composing the top-level window.

The VM opens the native Part Design sketch-plane selector with three visible
origin planes. Both variants use the same FreeCAD binary; recorded process maps
verify the loaded QtGui library. Captures cover unchanged redraws and a wider
window.

| FreeCAD / KWin | Frames matching X11 | Pixels above tolerance per frame |
| --- | ---: | ---: |
| Stock Wayland | 0/4 | 73,031 |
| Patched Wayland | 0/4 | 81 |
| Patched X11 | 0/4 | 2,518 |

Stock Wayland shows ghosting across the planes. Patched differences are
confined to plane outlines and labels. The stock X11 reference also varies
between runs at those edges. Two completed runs failed the pixel gate; a
third matched X11 in all four frames on both patched backends.

## Workaround and limits

Run the application through XWayland:

```sh
QT_QPA_PLATFORM=xcb your-app
```

This requires the XCB plugin and XWayland/X11.

The VM checks cover final buffer composition using software rendering.
Physical GPUs, direct scanout, and the original camera-only monitor artifact
still require hardware validation. Native `QOpenGLWindow` bypasses this widget
patch and needs separate coverage.
