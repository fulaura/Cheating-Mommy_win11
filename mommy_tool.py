#!/usr/bin/env python3
"""
Mommy Tool - Standalone ESP32 Device Server Launcher.
Receives camera capture uploads from ESP32, feeds them to the AI pipeline,
and sends back question number and option index for haptic vibration feedback.
"""
import os
import sys

# Ensure root is in sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core.security import enforce_runtime_security
from device.server import main

if __name__ == "__main__":
    enforce_runtime_security()
    main()

