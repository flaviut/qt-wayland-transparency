# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

import json
from pathlib import Path
import shutil
import sys

from PIL import Image, ImageChops

LABELS = {
    "initial-left": "Initial",
    "repeat-left": "Repeated frame",
    "moved-right": "Object moved right",
    "returned-left": "Object returned",
    "resized-left": "Window resized",
    "initial": "Initial",
    "repeat": "Repeated frame",
    "wide": "Wider window",
    "wide-repeat": "Repeated wide frame",
}


def build_suite(evidence, output):
    summary = json.loads((evidence / "summary.json").read_text())
    name = summary.get("application", summary["backend"])
    cases = {}
    for row in summary["baseline"]:
        case, state = row["case"], row["state"]
        frame = {"label": LABELS.get(state, state)}
        crops = []
        sizes = []
        for variant, label in (("baseline", "unpatched"), ("patched", "patched")):
            source = evidence / variant / case / f"{state}.vm.png"
            target = Path("snapshots") / name / case / f"{state}.{label}.vm.png"
            (output / target).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, output / target)
            frame[label] = str(target)
            with Image.open(source) as image:
                frame["width"], frame["height"] = image.size
                sizes.append(image.size)
            crops.append(Image.open(source.with_name(f"{state}.client.png")).convert("RGB"))

        # Compare the rendered viewport; clocks and decorations are unrelated.
        if sizes[0] != sizes[1] or crops[0].size != crops[1].size:
            raise ValueError(f"Unaligned viewport sizes: {name}/{case}/{state}")
        error = max(high for _, high in ImageChops.difference(*crops).getextrema())
        frame["changed"] = error > 2
        frame["max_channel_error"] = error
        cases.setdefault(case, []).append(frame)

    return {"id": name, "title": summary.get("title", {"kwin": "KWin", "gnome": "GNOME"}.get(name, name)),
            "cases": [{"name": case, "frames": frames} for case, frames in sorted(cases.items())]}


template, destination, *inputs = sys.argv[1:]
output = Path(destination)
output.mkdir(parents=True, exist_ok=True)
suites = [build_suite(Path(path), output) for path in inputs]
data = json.dumps(suites, indent=2)
html = Path(template).read_text().replace("/* SUITES */ []", data)
(output / "index.html").write_text(html)
(output / "comparisons.json").write_text(data + "\n")
