"""兼容原有独立脚本入口。"""
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ensp_forge.pcap import *

if __name__ == '__main__':
    try:
        main()
    except OSError as exc:
        raise SystemExit(str(exc)) from None
