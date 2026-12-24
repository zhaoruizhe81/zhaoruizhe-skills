"""独立校准 HEX 的命令行入口。"""
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proteus_compose.calibration import make_hex


if __name__ == '__main__':
    print(make_hex(), end='')
