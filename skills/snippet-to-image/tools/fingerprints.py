"""Build the portable visual reference for the installed snip verify command."""
import argparse
import json
import sys

if __package__:
    from .verify import EXAMPLES, REFERENCE, SUITES
    from .visual_diff import fingerprint
else:
    from verify import EXAMPLES, REFERENCE, SUITES
    from visual_diff import fingerprint


def inventory():
    inputs = []
    for file in sorted(EXAMPLES.rglob('*')):
        relative = file.relative_to(EXAMPLES)
        if any(part.startswith('.') or part == '__pycache__' for part in relative.parts):
            continue
        if file.is_symlink():
            raise ValueError(f'回归输入含符号链接 {file}')
        if file.is_file() and not (file.parent == EXAMPLES and file.suffix.lower() == '.png'):
            inputs.append(relative.as_posix())
    images = {name: fingerprint(EXAMPLES / name) for suite in SUITES.values() for name in suite}
    for name, image in images.items():
        if not image['dpi'] or any(abs(v - 300) >= .1 for v in image['dpi']):
            raise ValueError(f'{name} 应为 300 DPI')
    return dict(inputs=inputs, images=images)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data = inventory()
    text = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    if args.check:
        if not REFERENCE.exists() or REFERENCE.read_text(encoding='utf-8') != text:
            print('核对基准后运行 python3 -B tools/fingerprints.py 更新回归摘要', file=sys.stderr)
            return 1
    else:
        REFERENCE.write_text(text, encoding='utf-8')
    print(f"{len(data['inputs'])} 个输入，{len(data['images'])} 张基准图")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
