#!/usr/bin/env python3
"""
Cheating Mommy - Device Camera Rotation Calibrator.

Starts the ESP32 discovery and HTTP receiver without calling AI,
displaying photos in an interactive viewport with rotation presets (0°, 90°, 180°, 270°)
and custom degree slider. Saves rotation to config.json.
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from tools.rotate_image_device import main

if __name__ == "__main__":
    main()

