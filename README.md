# Qt Wayland transparency regression

Reproduce QTBUG-132197 and verify the proposed Qt patch using NixOS VM screenshots.

[Report](https://flaviut.github.io/qt-wayland-transparency/) · [VM comparisons](https://flaviut.github.io/qt-wayland-transparency/viewer/) · [Test plan](PLAN.md)

Run on Linux with Nix and KVM:

```sh
nix flake check path:.
nix build path:.#viewer -o result-viewer
```

Open `result-viewer/index.html`. References are actual X11 captures in the same VM.

The published captures and assertions are in `docs/evidence/`; each suite has a
`manifest.txt` and `red-green.json`. GitHub Pages serves `docs/` from `main`.
