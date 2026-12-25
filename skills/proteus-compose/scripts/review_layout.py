"""Review an existing Proteus Compose scene snapshot without Proteus."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proteus_compose.layout_review import review
from proteus_compose.pipeline import dump
from proteus_compose.snapshots import load, read_json


def main(argv=None):
    parser = argparse.ArgumentParser(description='复核原理图版面快照并输出 SVG。')
    parser.add_argument('scene', type=Path, help='已导出的 .scene.json')
    parser.add_argument('--config', type=Path, help='独立版面配置 JSON')
    parser.add_argument('-o', '--output', type=Path, required=True, help='新建输出目录')
    args = parser.parse_args(argv)
    try:
        scene = load(args.scene, 'scene')
        config = read_json(args.config) if args.config is not None else {}
        if args.config is not None and (not isinstance(config, dict) or 'schemaVersion' not in config):
            raise ValueError('版面配置需要 schemaVersion 1')
        clean, marked, report = review(scene, config)
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / 'layout.svg').write_text(clean, encoding='utf-8', newline='\n')
        (args.output / 'layout.marked.svg').write_text(marked, encoding='utf-8', newline='\n')
        dump(args.output / 'layout.report.json', report)
    except (OSError, ValueError, OverflowError) as err:
        parser.exit(2, f'{parser.prog}: {err}\n')
    print(f'{args.output}: 已证实 {len(report["verified"])} 项，建议 {len(report["suggestions"])} 项')
    return int(report['status'] == 'fail')


if __name__ == '__main__':
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(main())
