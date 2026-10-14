# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

{ pkgs }:

let
  pythonPkgs = pkgs.python311Packages;
  pyside = pythonPkgs.pyside6.overrideAttrs (old: {
    buildInputs = [
      pythonPkgs.ninja
      pythonPkgs.packaging
      pythonPkgs.setuptools
      pkgs.qt6.qtbase
      pkgs.qt6.qtsvg
      pkgs.qt6.qttools
    ];
    cmakeFlags = old.cmakeFlags ++ [
      "-DMODULES=Core;Gui;Widgets;Network;Xml;Svg;UiTools;OpenGL;OpenGLWidgets"
    ];
  });
  pythonDeps = with pythonPkgs; [
    pivy
    pyside
    shiboken6
    python
  ];
  disabled = [
    "ADDONMGR"
    "ASSEMBLY"
    "BIM"
    "CAM"
    "DRAFT"
    "DRAWING"
    "FEM"
    "FLAT_MESH"
    "HELP"
    "IDF"
    "IMPORT"
    "INSPECTION"
    "JTREADER"
    "MEASURE"
    "MESH"
    "MESH_PART"
    "OPENSCAD"
    "PLOT"
    "POINTS"
    "REVERSEENGINEERING"
    "ROBOT"
    "SHOW"
    "SMESH"
    "SPREADSHEET"
    "START"
    "SURFACE"
    "TECHDRAW"
    "TEST"
    "TUX"
    "WEB"
  ];
  patchedQt = pkgs.qt6.overrideScope (
    final: prev: {
      qtbase = prev.qtbase.overrideAttrs (old: {
        patches = (old.patches or [ ]) ++ [ ./opaque-composition.patch ];
      });
    }
  );
  baseline = pkgs.stdenv.mkDerivation {
    pname = "freecad-transparency";
    version = "1.0.0";
    requiredSystemFeatures = [ "big-parallel" ];
    src = pkgs.fetchFromGitHub {
      owner = "FreeCAD";
      repo = "FreeCAD";
      rev = "1.0.0";
      hash = "sha256-u7RYSImUMAgKaAQSAGCFha++RufpZ/QuHAirbSFOUCI=";
      fetchSubmodules = true;
    };
    patches = [
      "${pkgs.path}/pkgs/by-name/fr/freecad/0001-NIXOS-don-t-ignore-PYTHONPATH.patch"
    ];
    nativeBuildInputs = [
      pkgs.cmake
      pkgs.ninja
      pkgs.pkg-config
      pkgs.swig
      pkgs.qt6.wrapQtAppsHook
    ];
    buildInputs =
      with pkgs;
      [
        boost183
        coin3d
        eigen
        fmt_10
        libGLU
        libspnav
        libxmu
        microsoft-gsl
        opencascade-occt_7_6
        xercesc
        yaml-cpp
        zlib
        pkgs.qt6.qtbase
        pkgs.qt6.qtsvg
        pkgs.qt6.qttools
      ]
      ++ pythonDeps;
    cmakeFlags = [
      "-Wno-dev"
      "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"
      "-DFREECAD_QT_VERSION=6"
      "-DBUILD_QT5=OFF"
      "-DBUILD_QT6=ON"
      "-DINSTALL_TO_SITEPACKAGES=OFF"
      "-DENABLE_DEVELOPER_TESTS=OFF"
      "-DSHIBOKEN_INCLUDE_DIR=${pythonPkgs.shiboken6}/include"
      "-DSHIBOKEN_LIBRARY=Shiboken6::libshiboken"
      "-DPYSIDE_INCLUDE_DIR=${pyside}/include;${pyside}/include/PySide6/QtCore;${pyside}/include/PySide6/QtWidgets;${pyside}/include/PySide6/QtGui"
      "-DPYSIDE_LIBRARY=PySide6::pyside6"
    ]
    ++ map (name: "-DBUILD_${name}=OFF") disabled;
    qtWrapperArgs = [
      "--set COIN_GL_NO_CURRENT_CONTEXT_CHECK 1"
      "--prefix PYTHONPATH : ${pythonPkgs.makePythonPath pythonDeps}"
    ];
  };
in
{
  inherit baseline;
  patched =
    pkgs.runCommand "freecad-transparency-patched-1.0.0"
      {
        nativeBuildInputs = [ pkgs.makeWrapper ];
      }
      ''
        mkdir -p "$out/bin"
        makeWrapper ${baseline}/bin/FreeCAD "$out/bin/FreeCAD" \
          --prefix LD_LIBRARY_PATH : "${patchedQt.qtbase}/lib"
      '';
}
