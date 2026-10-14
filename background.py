# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

import colorsys
import sys
from PIL import Image

row = bytes(round(c * 255) for x in range(1024)
            for c in colorsys.hsv_to_rgb((5 * x / 1024) % 1, 0.85, 0.65))
Image.frombytes("RGB", (1024, 768), row * 768).save(sys.argv[1])
