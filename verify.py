# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

import json
from pathlib import Path
import sys
from PIL import Image, ImageChops

evidence = Path(sys.argv[1])
summary = json.loads((evidence / "summary.json").read_text())
for variant in ("x11", "baseline", "patched", "patched-x11"):
    assert len(summary[variant]) == 30, f"Incomplete {variant} captures"
for variant in ("patched", "patched-x11"):
    assert all(r["passed"] for r in summary[variant]), f"{variant} differs from X11"
controls = [r for r in summary["baseline"] if r["case"] not in {"opaque-normal-zero", "opaque-normal-half"}]
assert all(r["passed"] for r in controls), "Baseline controls differ from X11"
reproduced = any(not r["passed"] for r in summary["baseline"]
                 if r["case"] == "opaque-normal-half")
if summary["backend"] == "kwin":
    assert reproduced, "Unpatched Qt did not reproduce the defect"
else:
    assert all(r["passed"] for r in summary["baseline"]), "GNOME baseline differs from X11"


def repeat_error(variant):
    folder = evidence / variant / "opaque-normal-half"
    first = Image.open(folder / "initial-left.client.png").convert("RGB")
    repeat = Image.open(folder / "repeat-left.client.png").convert("RGB")
    return max(high for _, high in ImageChops.difference(first, repeat).getextrema())


errors = {v: repeat_error(v) for v in ("x11", "baseline", "patched", "patched-x11")}
if summary["backend"] == "gnome":
    assert errors["baseline"] <= 2, "GNOME baseline accumulated repeated frames"
assert all(errors[v] <= 2 for v in ("x11", "patched", "patched-x11")), "Repeated frames changed"
print(json.dumps({"backend": summary["backend"], "passed": True,
                  "baseline_reproduced": reproduced,
                  "repeat_max_channel_error": errors}, indent=2, sort_keys=True))
