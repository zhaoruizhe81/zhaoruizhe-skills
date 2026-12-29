"""只读检查本工具生成的 PBIP，可按原始 spec 核对。"""
import argparse

if __package__:
    from .pbip.bindings import describe
    from .pbip.readback import check
else:
    from pbip.bindings import describe
    from pbip.readback import check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('projects', nargs='*', metavar='PROJECT',
                        help='工程路径（可省略 .pbip），默认检查 build 下的财务和销售工程')
    parser.add_argument('--spec', help='与单个工程对应的原始 spec.json')
    parser.add_argument('--bindings', action='store_true', help='逐项显示真实投影、聚合、激活状态与别名')
    parser.add_argument('--strict', action='store_true', help='布局警告也视为失败')
    args = parser.parse_args()
    if args.spec and len(args.projects) != 1:
        parser.error('--spec 需要指定一个工程')
    failures = []
    warnings = []
    for project in args.projects or ['build/finance/FinanceDemo', 'build/sales/SalesDemo']:
        rows = [] if args.bindings else None
        issues = []
        errors, count = check(project, args.spec, bindings=rows, warnings=issues)
        warnings.extend(issues)
        failures.extend(errors)
        print(f'{project}: {count} visuals checked')
        for issue in issues:
            print(f'[WARN] {issue}')
        for row in rows or ():
            print(describe(row))
    if failures:
        print('\n'.join(failures))
        raise SystemExit(1)
    if warnings:
        print(f'布局预检有 {len(warnings)} 个警告，请在 Desktop 复核')
        if args.strict:
            raise SystemExit(1)
        return
    print('all invariants OK' if not args.spec else 'PBIP 与 spec 的静态核对通过')


if __name__ == '__main__':
    main()
