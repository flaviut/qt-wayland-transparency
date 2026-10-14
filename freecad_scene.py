# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

import json
import os
from pathlib import Path

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtOpenGLWidgets, QtWidgets

state = Path(os.environ["FREECAD_STATE_DIR"])
main = Gui.getMainWindow()

# Show the three translucent origin planes.
Gui.activateWorkbench("PartDesignWorkbench")
document = App.newDocument("Transparency")
Gui.runCommand("PartDesign_NewSketch", 0)
view = Gui.activeDocument().activeView()
view.viewAxonometric()

mdi = main.findChild(QtWidgets.QMdiArea)
viewport = mdi.findChild(QtOpenGLWidgets.QOpenGLWidget)
planes = main.findChild(QtWidgets.QListWidget, "listWidget")
assert viewport is not None, "Missing native OpenGL viewport"
assert Gui.Control.activeDialog(), "Missing native plane selector"
assert planes is not None and planes.count() == 3, "Missing origin planes"

frame = -1
renderer = None


def write_status(name, data):
    temporary = state / (name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    temporary.replace(state / name)


def presented():
    global renderer
    if frame < 0:
        return

    if renderer is None:
        viewport.makeCurrent()
        renderer = viewport.context().functions().glGetString(0x1F01)  # GL_RENDERER
        viewport.doneCurrent()

    position = viewport.mapTo(main, QtCore.QPoint(0, 0))
    window = main.windowHandle()
    write_status("presented.json", {
        "frame": frame,
        "width": main.width(),
        "height": main.height(),
        "viewport": [position.x(), position.y(), viewport.width(), viewport.height()],
        "frame_top": window.frameMargins().top(),
        "requested_alpha": window.requestedFormat().alphaBufferSize(),
        "actual_alpha": window.format().alphaBufferSize(),
        "qt_version": QtCore.qVersion(),
        "renderer": renderer,
        "freecad_version": App.Version(),
        "platform": QtWidgets.QApplication.platformName(),
        "title": main.windowTitle(),
        "planes": [planes.item(i).text() for i in range(planes.count())],
        "dialog": bool(Gui.Control.activeDialog()),
    })


def poll():
    global frame
    command = state / "command"
    if not command.exists():
        return

    text = command.read_text().strip()
    if not text:
        return

    next_frame = int(text)
    if next_frame == frame:
        return

    if next_frame < 0:
        Gui.Control.closeDialog()
        App.closeDocument(document.Name)
        QtWidgets.QApplication.quit()
        return

    frame = next_frame
    if frame == 0:
        main.showNormal()
        main.resize(960, 720)
        QtWidgets.QApplication.processEvents()
        view.fitAll()

    if frame == 2:
        main.resize(1280, 720)

    main.setWindowTitle(f"FreeCAD sketch-plane selector — frame {frame}")
    viewport.update()


viewport.frameSwapped.connect(presented)
timer = QtCore.QTimer(main)
timer.timeout.connect(poll)
timer.start(50)
write_status("ready.json", {"ready": True})
