# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

"""Capture FreeCAD's production plane selector from the VM display."""

import json
from pathlib import Path
import re
import shlex
import shutil
import time

from PIL import Image, ImageChops

from analyzer import compare
from vm_test import capture_desktop, set_wallpaper, user_command


STATES = ("initial", "repeat", "wide", "wide-repeat")
CASE = "freecad-sketch-plane-selector"


def window_geometry(machine, title, token):
    # The compositor knows real client coordinates; Wayland clients do not.
    script = "const windows = workspace.windowList().filter(w => w.caption === " + json.dumps(title) + "); " \
        "if (windows.length !== 1) { throw new Error('FreeCAD window missing'); } " \
        "const r = windows[0].clientGeometry; " \
        "console.log(" + json.dumps(token) + " + JSON.stringify({x:r.x,y:r.y,width:r.width,height:r.height}));"
    path = f"/tmp/{token}.js"
    machine.succeed(f"printf '%s' {shlex.quote(script)} > {path}")
    prefix = "qdbus org.kde.KWin /Scripting org.kde.kwin.Scripting."
    machine.succeed(user_command(f"{prefix}loadScript {path} {token}"))
    machine.succeed(user_command(prefix + "start"))
    command = f"journalctl --no-pager -o cat | grep -F {token}"
    machine.wait_until_succeeds(command, timeout=30)
    output = machine.succeed(command)
    machine.succeed(user_command(f"{prefix}unloadScript {token}"))
    match = re.search(re.escape(token) + r"(\{[^\n]+\})", output)
    assert match, output
    return json.loads(match.group(1))


def repeat_error(folder):
    errors = {}
    for first_state, repeat_state in (("initial", "repeat"), ("wide", "wide-repeat")):
        first = Image.open(folder / f"{first_state}.client.png").convert("RGB")
        repeat = Image.open(folder / f"{repeat_state}.client.png").convert("RGB")
        errors[first_state] = max(high for _, high in ImageChops.difference(first, repeat).getextrema())

    return errors


def capture_viewport(machine, png, box):
    # Two stable display captures exclude an unfinished compositor repaint.
    previous = None
    deadline = time.monotonic() + 30
    while True:
        machine.screenshot(str(png))
        image = Image.open(png).convert("RGB")
        assert box[0] >= 0 and box[1] >= 0 and box[2] <= image.width and box[3] <= image.height
        viewport = image.crop(box)
        if previous is not None and ImageChops.difference(previous, viewport).getbbox() is None:
            return viewport
        assert time.monotonic() < deadline, "Native viewport did not settle"
        previous = viewport
        time.sleep(0.1)


def run_freecad(machine, out_dir, applications, background):
    evidence = out_dir / "evidence"
    evidence.mkdir()
    shutil.copyfile(background, evidence / "rainbow-background.png")
    machine.start()
    machine.wait_for_unit("display-manager.service")
    machine.wait_until_succeeds(user_command("systemctl --user show-environment | grep '^WAYLAND_DISPLAY='"), timeout=180)
    support_command = user_command("qdbus org.kde.KWin /KWin org.kde.KWin.supportInformation")
    machine.wait_until_succeeds(support_command, timeout=60)
    support = machine.succeed(support_command)
    assert "Compositing Type: OpenGL" in support and "llvmpipe" in support.lower(), support
    (evidence / "compositor.txt").write_text(support)
    set_wallpaper(machine, "kwin")
    machine.send_monitor_command("mouse_move 10000 10000")
    capture_desktop(machine, evidence / "desktop.vm.png", background, "kwin")

    variants = (("x11", applications["baseline"], "xcb"),
                ("baseline", applications["baseline"], "wayland"),
                ("patched", applications["patched"], "wayland"),
                ("patched-x11", applications["patched"], "xcb"))
    summary = {"backend": "kwin", "application": "freecad", "title": "FreeCAD 1.0.0 — KWin"}
    libraries = {}
    for variant, executable, platform in variants:
        dest = evidence / variant / CASE
        dest.mkdir(parents=True)
        state_dir = f"/tmp/freecad-{variant}"
        unit = f"freecad-{variant}"
        machine.succeed(f"install -d -o alice -g users {state_dir}")
        command = f"systemd-run --user --unit={unit} --collect " \
            f"--setenv=QT_QPA_PLATFORM={platform} --setenv=WAYLAND_DEBUG=1 " \
            f"--setenv=FREECAD_STATE_DIR={state_dir} " \
            f"{shlex.quote(executable)} -u {state_dir}/user.cfg -s {state_dir}/system.cfg " \
            "/etc/transparency/freecad_scene.FCMacro"
        machine.succeed(user_command(command))
        machine.wait_for_file(f"{state_dir}/ready.json", timeout=120)
        pid = machine.succeed(user_command(f"systemctl --user show -p MainPID --value {unit}")).strip()
        maps = machine.succeed(f"cat /proc/{pid}/maps")
        (dest / "runtime-maps.txt").write_text(maps)
        gui_paths = set(re.findall(r"/nix/store/\S+/lib/libQt6Gui\.so[^\s]*", maps))
        assert len(gui_paths) == 1, gui_paths
        libraries[variant] = gui_paths.pop()
        summary[variant] = []
        for frame, name in enumerate(STATES):
            machine.succeed(f"printf '%s' {frame} > {state_dir}/command")
            machine.wait_until_succeeds(
                f"test -f {state_dir}/presented.json && grep -q '\"frame\": {frame}' {state_dir}/presented.json",
                timeout=30)
            status = json.loads(machine.succeed(f"cat {state_dir}/presented.json"))
            assert status["width"] == (960 if frame < 2 else 1280) and status["height"] == 720, status
            assert status["platform"] == platform and status["dialog"], status
            assert len(status["planes"]) == 3, status
            assert status["freecad_version"][:3] == ["1", "0", "0"], status
            assert "llvmpipe" in status["renderer"].lower(), status
            geometry = window_geometry(machine, status["title"], f"freecad-geometry-{variant}-{frame}")
            assert geometry["width"] == status["width"] and geometry["height"] == status["height"], geometry
            status["client_geometry"] = geometry
            x, y, width, height = status["viewport"]
            x += int(geometry["x"])
            y += int(geometry["y"])
            status["viewport_box"] = [x, y, x + width, y + height]
            if variant != "x11":
                reference_status = json.loads((evidence / "x11" / CASE / f"{name}.status.json").read_text())
                assert status["qt_version"] == reference_status["qt_version"], status
            if variant == "patched":
                baseline_status = json.loads((evidence / "baseline" / CASE / f"{name}.status.json").read_text())
                assert status["client_geometry"] == baseline_status["client_geometry"], status
                assert status["viewport_box"] == baseline_status["viewport_box"], status
            png = dest / f"{name}.vm.png"
            viewport = dest / f"{name}.client.png"
            capture_viewport(machine, png, tuple(status["viewport_box"])).save(viewport)
            (dest / f"{name}.status.json").write_text(json.dumps(status, indent=2, sort_keys=True) + "\n")
            report = compare(evidence / "x11" / CASE / f"{name}.client.png", viewport, dest / name)
            summary[variant].append({"case": CASE, "state": name, "passed": report["passed"], "bad_pixels": report["bad_pixels"]})

        log = machine.succeed(user_command(f"journalctl --user -u {unit} --no-pager -o cat"))
        if platform == "wayland":
            assert re.search(r"zxdg_toplevel_decoration_v1.*configure\(2\)", log), "Server decorations missing"
        (dest / "protocol.log").write_text(log)
        machine.succeed(f"printf '%s' -1 > {state_dir}/command")
        machine.wait_until_fails(user_command(f"systemctl --user is-active --quiet {unit}"), timeout=30)

    (evidence / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    errors = {variant: repeat_error(evidence / variant / CASE) for variant, _, _ in variants}
    assert libraries["x11"] == libraries["baseline"], libraries
    assert libraries["patched"] == libraries["patched-x11"], libraries
    assert libraries["baseline"] != libraries["patched"], libraries
    gates = {
        "baseline_reproduced": any(not row["passed"] for row in summary["baseline"]),
        "patched_matches_x11": all(row["passed"] for row in summary["patched"]),
        "patched_x11_matches_x11": all(row["passed"] for row in summary["patched-x11"]),
        "repeated_frames_stable": all(error <= 2 for variant in ("x11", "patched", "patched-x11")
                                      for error in errors[variant].values()),
    }
    report = {"passed": all(gates.values()), "gates": gates,
              "repeat_max_channel_error": errors, "qt_gui": libraries}
    (evidence / "red-green.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    files = sorted(str(path.relative_to(evidence)) for path in evidence.rglob("*") if path.is_file())
    (evidence / "manifest.txt").write_text("\n".join(files) + "\n")
