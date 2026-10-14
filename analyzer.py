# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

"""Compare GL regions cropped from actual VM screenshots."""

import json
from pathlib import Path

from PIL import Image, ImageChops


MARKER = ((255, 0, 255), (0, 255, 255), (255, 255, 0), (0, 0, 0))
TOLERANCE = 2


def find_frame(image, frame):
    """Return the client origin when its marker and frame bits are displayed."""
    if not 0 <= frame < 16:
        raise ValueError("Frame must fit the four marker bits")

    image = image.convert("RGB")
    row = b"".join(bytes(color) * 8 for color in MARKER)
    pixels = image.tobytes()
    position = pixels.find(row)
    while position >= 0:
        y, remainder = divmod(position, image.width * 3)
        x, channel = divmod(remainder, 3)
        if channel == 0 and x >= 16 and y >= 16 and x + 72 <= image.width and y + 8 <= image.height:
            marker = image.crop((x, y, x + 32, y + 8))
            bits = [255 if frame & (1 << bit) else 0 for bit in range(4)]
            expected_bits = b"".join(bytes((value,) * 3) * 8 for value in bits)
            displayed_bits = image.crop((x + 40, y, x + 72, y + 8))
            if marker.tobytes() == row * 8 and displayed_bits.tobytes() == expected_bits * 8:
                return x - 16, y - 16

        position = pixels.find(row, position + 1)

    return None


def save_client(vm_png: Path, status: dict, frame: int, stem: Path) -> Path:
    image = Image.open(vm_png).convert("RGB")
    origin = find_frame(image, frame)
    if origin is None or status["frame"] != frame:
        raise ValueError("Screenshot and status must show the requested frame")

    left, top = origin[0] + 16, origin[1] + 48
    box = (left, top, left + status["width"] - 32, top + status["height"] - 96)
    if box[2] <= left or box[3] <= top or box[2] > image.width or box[3] > image.height:
        raise ValueError("GL region extends outside the VM screenshot")

    output = Path(f"{stem}.client.png")
    output.parent.mkdir(parents=True, exist_ok=True)
    image.crop(box).save(output)
    return output


def compare(reference_png: Path, actual_png: Path, stem: Path) -> dict:
    reference = Image.open(reference_png).convert("RGB")
    actual = Image.open(actual_png).convert("RGB")
    if reference.size != actual.size:
        raise ValueError("Reference and actual crops have different dimensions")

    difference = ImageChops.difference(reference, actual)
    errors = list(difference.getdata())
    bad_pixels = sum(max(pixel) > TOLERANCE for pixel in errors)
    report = {
        "reference": Path(reference_png).name,
        "actual": Path(actual_png).name,
        "tolerance": TOLERANCE,
        "max_channel_error": max(max(pixel) for pixel in errors),
        "bad_pixels": bad_pixels,
        "passed": bad_pixels == 0,
    }

    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    difference.point(lambda value: min(255, value * 4)).save(f"{stem}.diff.png")
    Path(f"{stem}.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report
