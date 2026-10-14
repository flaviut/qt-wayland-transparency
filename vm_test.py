# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

import json
from pathlib import Path
import re
import shlex
import shutil
import time

from PIL import Image
from analyzer import compare, find_frame, save_client

CASES = ("opaque-normal-zero", "opaque-normal-half", "opaque-normal-one",
         "opaque-stacked-half", "translucent-normal-half", "translucent-stacked-half")
STATES = ("initial-left", "repeat-left", "moved-right", "returned-left", "resized-left")


def user_command(command):
    return "runuser -u alice -- env XDG_RUNTIME_DIR=/run/user/1000 " \
        "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus " + command


def set_wallpaper(machine, backend):
    uri = "file:///etc/transparency/background.png"
    if backend == "gnome":
        for key in ("picture-uri", "picture-uri-dark"):
            machine.succeed(user_command(f"gsettings set org.gnome.desktop.background {key} {uri}"))
        machine.succeed(user_command("gsettings set org.gnome.mutter center-new-windows true"))
        machine.succeed(user_command("gsettings set org.gnome.desktop.interface enable-animations false"))
        return

    command = "qdbus org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript "
    script = "if (!desktops().length) { throw new Error('Desktop not ready'); } " \
        "for (const d of desktops()) { d.wallpaperPlugin='org.kde.image'; " \
        "d.currentConfigGroup=['Wallpaper','org.kde.image','General']; " \
        f"d.writeConfig('Image','{uri}'); d.writeConfig('FillMode',2); }}"
    machine.wait_until_succeeds(user_command(command + shlex.quote(script)), timeout=60)


def capture_desktop(machine, path, background, backend):
    wallpaper = Image.open(background).convert("RGB")
    colors = [wallpaper.getpixel((wallpaper.width * i // 4, 0)) for i in (1, 2, 3)]
    deadline = time.monotonic() + 30
    while True:
        machine.screenshot(str(path))
        desktop = Image.open(path).convert("RGB")
        pixels = [desktop.getpixel((desktop.width * i // 4, 64)) for i in (1, 2, 3)]
        if all(abs(a - b) <= 2 for pixel, color in zip(pixels, colors) for a, b in zip(pixel, color)):
            return
        if backend == "gnome":
            machine.send_key("esc")
        assert time.monotonic() < deadline, "Rainbow wallpaper was not displayed"
        time.sleep(0.1)


def capture(machine, path, frame, backend):
    deadline = time.monotonic() + 30
    while True:
        machine.screenshot(str(path))
        origin = find_frame(Image.open(path), frame)
        if origin is not None:
            return origin
        # GNOME's startup overview may initially ignore Escape.
        if backend == "gnome":
            machine.send_key("esc")
        assert time.monotonic() < deadline, f"Frame {frame} was not displayed"
        time.sleep(0.1)


def run_matrix(machine, out_dir, backend, fixtures, background):
    evidence = out_dir / "evidence"
    evidence.mkdir()
    shutil.copyfile(background, evidence / "rainbow-background.png")
    machine.start()
    machine.wait_for_unit("display-manager.service")
    machine.wait_until_succeeds(user_command("systemctl --user show-environment | grep '^WAYLAND_DISPLAY='"), timeout=180)
    if backend == "kwin":
        command = user_command("qdbus org.kde.KWin /KWin org.kde.KWin.supportInformation")
        machine.wait_until_succeeds(command, timeout=60)
        support = machine.succeed(command)
        assert "Compositing Type: OpenGL" in support
        (evidence / "compositor.txt").write_text(support)
    set_wallpaper(machine, backend)
    machine.send_monitor_command("mouse_move 10000 10000")
    capture_desktop(machine, evidence / "desktop.vm.png", background, backend)

    variants = (("x11", fixtures["baseline"], "xcb"),
                ("baseline", fixtures["baseline"], "wayland"),
                ("patched", fixtures["patched"], "wayland"),
                ("patched-x11", fixtures["patched"], "xcb"))
    summary = {"backend": backend, "x11": [], "baseline": [], "patched": [], "patched-x11": []}
    for variant, executable, platform in variants:
        for case in CASES:
            dest = evidence / variant / case
            dest.mkdir(parents=True)
            state_dir = f"/tmp/transparency-{variant}-{case}"
            unit = f"transparency-{variant}-{case}"
            machine.succeed(f"install -d -o alice -g users {state_dir}")
            command = f"systemd-run --user --unit={unit} --collect " \
                f"--setenv=QT_QPA_PLATFORM={platform} --setenv=WAYLAND_DEBUG=1 " \
                f"{shlex.quote(executable)} {case} {state_dir}"
            machine.succeed(user_command(command))
            machine.wait_for_file(f"{state_dir}/ready.json", timeout=30)
            for frame, name in enumerate(STATES):
                machine.succeed(f"printf '%s' {frame} > {state_dir}/command")
                machine.wait_until_succeeds(
                    f"test -f {state_dir}/presented.json && "
                    f"grep -q '\"frame\": {frame}' {state_dir}/presented.json", timeout=30)
                status = json.loads(machine.succeed(f"cat {state_dir}/presented.json"))
                assert status["platform"] == platform
                assert "llvmpipe" in status["renderer"].lower()
                if backend == "gnome" and platform == "wayland":
                    assert status["frame_top"] > 0, "Qt client decorations are missing"
                stem = dest / name
                png = dest / f"{name}.vm.png"
                status["client_origin"] = list(capture(machine, png, frame, backend))
                client = save_client(png, status, frame, stem)
                (dest / f"{name}.status.json").write_text(json.dumps(status, indent=2, sort_keys=True) + "\n")
                reference = evidence / "x11" / case / f"{name}.client.png"
                report = compare(reference, client, stem)
                summary[variant].append({"case": case, "state": name, "passed": report["passed"]})

            log = machine.succeed(user_command(f"journalctl --user -u {unit} --no-pager -o cat"))
            if backend == "kwin" and platform == "wayland":
                assert re.search(r"zxdg_toplevel_decoration_v1.*configure\(2\)", log), "Server decorations missing"
            (dest / "protocol.log").write_text(log)
            machine.succeed(f"printf '%s' -1 > {state_dir}/command")
            machine.wait_until_fails(user_command(f"systemctl --user is-active --quiet {unit}"), timeout=30)

    (evidence / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    files = sorted(str(p.relative_to(evidence)) for p in evidence.rglob("*") if p.is_file())
    (evidence / "manifest.txt").write_text("\n".join(files) + "\n")
