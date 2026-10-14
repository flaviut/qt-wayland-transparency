# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

{
  pkgs,
  baseline,
  patched,
  background,
  helpers,
}:

let
  controller = pkgs.python3Packages.buildPythonPackage {
    pname = "freecad-transparency-test";
    version = "1";
    format = "other";
    src = pkgs.lib.fileset.toSource {
      root = ./.;
      fileset = ./freecad_test.py;
    };
    installPhase = ''
      mkdir -p "$out/${pkgs.python3.sitePackages}"
      cp freecad_test.py "$out/${pkgs.python3.sitePackages}/"
    '';
  };
in
pkgs.testers.runNixOSTest {
  name = "freecad-wayland-transparency";
  extraPythonPackages = p: [
    p.pillow
    helpers
    controller
  ];

  nodes.machine = { ... }: {
    users.users.alice = {
      isNormalUser = true;
      uid = 1000;
      password = "";
    };
    services.displayManager.autoLogin = {
      enable = true;
      user = "alice";
    };
    services.desktopManager.plasma6.enable = true;
    services.displayManager.plasma-login-manager.enable = true;
    services.displayManager.defaultSession = "plasma";
    hardware.graphics.enable = true;
    virtualisation = {
      memorySize = 4096;
      cores = 4;
      resolution = {
        x = 1920;
        y = 1080;
      };
      qemu.options = [
        "-vga none"
        "-device virtio-vga,xres=1920,yres=1080"
      ];
    };
    environment.sessionVariables = {
      LIBGL_ALWAYS_SOFTWARE = "1";
      KWIN_COMPOSE = "O2";
    };
    environment.systemPackages = [ pkgs.kdePackages.qttools ];
    system.extraDependencies = [
      baseline
      patched
    ];
    environment.etc."transparency/background.png".source = background;
    environment.etc."transparency/freecad_scene.FCMacro".source = ./freecad_scene.py;
    environment.etc."xdg/kwinrc".text = ''
      [Windows]
      Placement=Centered
    '';
  };

  testScript = ''
    from pathlib import Path
    from freecad_test import run_freecad

    run_freecad(machine, Path(machine.out_dir), {
        "baseline": "${baseline}/bin/FreeCAD",
        "patched": "${patched}/bin/FreeCAD",
    }, Path("${background}"))
  '';
}
