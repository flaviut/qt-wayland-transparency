# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

{ pkgs }:

let
  lib = pkgs.lib;
  patchedQt = pkgs.qt6.overrideScope (
    final: prev: {
      qtbase = prev.qtbase.overrideAttrs (old: {
        patches = (old.patches or [ ]) ++ [ ./opaque-composition.patch ];
      });
    }
  );

  buildFixture =
    qt:
    pkgs.stdenv.mkDerivation {
      pname = "qt-transparency-fixture";
      version = "1";
      src = lib.fileset.toSource {
        root = ./.;
        fileset = lib.fileset.unions [
          ./CMakeLists.txt
          ./fixture.cpp
        ];
      };
      nativeBuildInputs = [
        pkgs.cmake
        qt.wrapQtAppsHook
      ];
      buildInputs = [
        qt.qtbase
        pkgs.libglvnd
      ];
    };

  baseline = buildFixture pkgs.qt6;
  patched = buildFixture patchedQt;
  python = pkgs.python3.withPackages (p: [ p.pillow ]);
  background = pkgs.runCommand "rainbow-background.png" { } ''
    ${python}/bin/python ${./background.py} "$out"
  '';
  helpers = pkgs.python3Packages.buildPythonPackage {
    pname = "qt-transparency-test-helpers";
    version = "1";
    format = "other";
    src = lib.fileset.toSource {
      root = ./.;
      fileset = lib.fileset.unions [
        ./analyzer.py
        ./vm_test.py
      ];
    };
    propagatedBuildInputs = [ pkgs.python3Packages.pillow ];
    installPhase = ''
      mkdir -p "$out/${pkgs.python3.sitePackages}"
      cp *.py "$out/${pkgs.python3.sitePackages}/"
    '';
  };

  makeTest =
    backend:
    pkgs.testers.runNixOSTest {
      name = "qt-transparency-${backend}";
      extraPythonPackages = p: [
        p.pillow
        helpers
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
        services.desktopManager.plasma6.enable = backend != "gnome";
        services.displayManager.plasma-login-manager.enable = backend != "gnome";
        services.desktopManager.gnome.enable = backend == "gnome";
        services.displayManager.gdm.enable = backend == "gnome";
        services.displayManager.defaultSession = if backend == "gnome" then "gnome" else "plasma";

        hardware.graphics.enable = true;
        virtualisation = {
          memorySize = 4096;
          cores = 4;
          resolution = {
            x = 1024;
            y = 768;
          };
          qemu.options = [
            "-vga none"
            "-device virtio-vga"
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
        environment.etc."xdg/kwinrc".text = ''
          [Windows]
          Placement=Centered
        '';
      };

      # Pixel failures remain artifacts; the separate checks enforce red/green.
      testScript = ''
        from pathlib import Path
        from vm_test import run_matrix

        run_matrix(machine, Path(machine.out_dir), "${backend}", {
            "baseline": "${baseline}/bin/transparency-fixture",
            "patched": "${patched}/bin/transparency-fixture",
        }, Path("${background}"))
      '';
    };

  tests = lib.genAttrs [ "kwin" "gnome" ] makeTest;
  freecad = import ./freecad.nix { inherit pkgs; };
  freecadTest = import ./freecad-test.nix {
    inherit pkgs background helpers;
    inherit (freecad) baseline patched;
  };
  viewer = pkgs.runCommand "qt-transparency-viewer" { } ''
    ${python}/bin/python ${./viewer.py} ${./viewer.html} "$out" \
      ${tests.kwin}/evidence ${tests.gnome}/evidence ${freecadTest}/evidence
  '';
  check =
    backend:
    pkgs.runCommand "qt-transparency-${backend}-red-green" { } ''
      mkdir "$out"
      ${python}/bin/python ${./verify.py} ${tests.${backend}}/evidence > "$out/red-green.json"
    '';
in
{
  inherit baseline patched;
  artifacts = lib.mapAttrs' (name: test: lib.nameValuePair "${name}-artifacts" test) tests // {
    inherit viewer;
    freecad-artifacts = freecadTest;
  };
  checks = lib.genAttrs [ "kwin" "gnome" ] check // {
    freecad = pkgs.runCommand "freecad-transparency-red-green" { } ''
      ${python}/bin/python -c 'import json, sys; assert json.load(open(sys.argv[1]))["passed"], "FreeCAD red/green failed"' \
        ${freecadTest}/evidence/red-green.json
      mkdir "$out"
      cp ${freecadTest}/evidence/red-green.json "$out/"
    '';
  };
}
