# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

{
  description = "QTBUG-132197 VM screenshot regression matrix";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

  outputs =
    { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; };
      matrix = import ./matrix.nix { inherit pkgs; };
    in
    {
      packages.${system} = matrix.artifacts;
      checks.${system} = matrix.checks;
    };
}
