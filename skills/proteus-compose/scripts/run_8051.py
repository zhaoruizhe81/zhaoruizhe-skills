"""离线运行四键八灯的 AT89C51 HEX，采集无按键时的 P1/P3 波形。"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from proteus_compose.firmware import execute


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--sim', type=Path, required=True, help='uCsim 0.9.12 的 ucsim_51 路径')
    parser.add_argument('--hex', type=Path, help='临时替代清单指定的固件，按当前目录解析')
    parser.add_argument('--duration-ms', type=int, default=6000, help='仿真毫秒数，默认 6000')
    parser.add_argument('--check-startup', action='store_true', help='核对复位后 2.5 秒内的 P3 自检')
    parser.add_argument('-o', '--out', type=Path, required=True, help='新目录')
    args = parser.parse_args(argv)
    try:
        report = execute(args.manifest, args.sim, args.out, override=args.hex,
                         duration_ms=args.duration_ms, check_startup=args.check_startup)
    except OSError as exc:
        parser.error(str(exc))
    print(report['status'], args.out / 'firmware.report.json', report.get('reason', ''))
    return report['exitCode']


if __name__ == '__main__':
    raise SystemExit(main())
