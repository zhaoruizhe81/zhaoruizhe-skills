"""Center the OLED within the native 200 DPI bitmap viewport of the measurement copy."""

import argparse
from pathlib import Path
from unittest.mock import patch
import build_demo

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--firmware", type=Path, required=True)
    parser.add_argument("-o", type=Path, required=True)
    args = parser.parse_args()
    with patch.object(
        build_demo.DsnBuilder,
        "_compute_centering_shift",
        staticmethod(lambda sch: (32, 41)),
    ):
        build_demo.build(args.firmware, args.o, fixture=True)
