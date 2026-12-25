"""Run the standalone STM32 firmware toolchain."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proteus_compose.toolchain import REPORT, execute


def parser():
    cli = argparse.ArgumentParser(description='CubeMX、Keil MDK 与 Proteus 固件交接')
    commands = cli.add_subparsers(dest='command', required=True)

    cube = commands.add_parser('cubemx', help='生成 .ioc 配置和 MDK-ARM 工程')
    cube.add_argument('--cubemx', type=Path, required=True, help='STM32CubeMX 可执行文件')
    source = cube.add_mutually_exclusive_group(required=True)
    source.add_argument('--ioc', type=Path, help='现有 CubeMX 配置')
    source.add_argument('--mcu', help='以芯片料号建立默认 CubeMX 配置')
    cube.add_argument('--name', default='Firmware')
    cube.add_argument('--firmware-package', type=Path, help='本机已安装的 Cube 固件包目录')

    mdk = commands.add_parser('mdk', help='重建一个 MDK 目标并验证新鲜 HEX')
    mdk.add_argument('--uv4', type=Path, required=True, help='UV4.exe 路径')
    mdk.add_argument('--source-root', type=Path, required=True, help='完整源码目录')
    mdk.add_argument('--project', type=Path, required=True, help='源码目录内的 .uvprojx')
    mdk.add_argument('--target', required=True, help='Keil TargetName')

    verify = commands.add_parser('verify', help='核对 HEX 与构建报告及预期变体')
    prepare = commands.add_parser('prepare', help='在新目录准备经过身份核对的 Proteus 运行副本')
    prepare.add_argument('--project', type=Path, required=True, help='已发布的 .pdsprj')
    prepare.add_argument('--receipt', type=Path, required=True, help='Proteus Compose 发布报告')

    for command in (mdk, verify, prepare):
        command.add_argument('--device', required=True, help='STM32 芯片完整料号，例如 STM32F401CCU6')
        command.add_argument('--variant', required=True, help='固件内嵌的 PROTEUS_VARIANT 标记')
    for command in (verify, prepare):
        command.add_argument('--firmware', type=Path, required=True, help='待核对的 .hex')
        command.add_argument('--identity', type=Path, required=True, help='本轮 MDK 构建报告')
    for command in (cube, mdk):
        command.add_argument('--scratch', type=Path, help='现有的 ASCII 工具暂存目录')
        command.add_argument('--timeout', type=float, default=120, help='工具超时秒数，最大 300')
    for command in (cube, mdk, verify, prepare):
        command.add_argument('-o', '--out', type=Path, required=True, help='本轮独立且尚不存在的输出目录')
    return cli


def main():
    args = parser().parse_args()
    try:
        report = execute(args)
    except (FileExistsError, ValueError) as exc:
        print(f'输出路径错误 {exc}', file=sys.stderr)
        return 1
    except OSError as exc:
        print(f'输出错误 {exc}', file=sys.stderr)
        return 2
    print(args.out / REPORT)
    if report['exitCode']:
        print(f'{report["stage"]} · {report["reason"]}', file=sys.stderr)
    return report['exitCode']


if __name__ == '__main__':
    sys.exit(main())
