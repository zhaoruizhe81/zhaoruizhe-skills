"""Freeze an external brief, replay its domain evidence and score raw observations."""

import json
import re
from pathlib import Path

from planning import require, unique

from . import challenge_metrics
from .project import encode, put, sha

_ID = r'[A-Za-z][A-Za-z0-9_]{0,30}'
_N = r'[0-9]{1,9}(?:\.[0-9]{1,12})?'
_UINT = r'[0-9]{1,9}'
_SIGNAL = rf'(?P<signal>{_ID})'
_AXIS = rf'轴\s+(?P<axis>{_ID})\s*'
_UNIT = r'\s*(?P<unit>米|弧度)'
_MIN = rf'\s*≥\s*(?P<minimum>{_N})\s*'
_MAX = rf'\s*≤\s*(?P<maximum>{_N})\s*'
_TARGET = rf'\s*(?P<target>-?{_N})\s*±\s*(?P<tolerance>{_N})'
_XYZ = rf'\(\s*(?P<x>-?{_N})\s*,\s*(?P<y>-?{_N})\s*,\s*(?P<z>-?{_N})\s*\)'
_COMMON = {'duration': rf'总时长{_MAX}秒'}
_AXIS_END = {'axis_end': rf'{_AXIS}末位\s*={_TARGET}{_UNIT}'}
_QUANTITY = re.compile(
    r'[≤≥<>=±%％]|至少|至多|不超过|不得超过|不低于|不高于|小于|大于|等于|'
    r'[零〇一二两三四五六七八九十百千万半壹贰叁肆伍陆柒捌玖拾佰仟]+\s*'
    r'(?:次|个|路|毫?秒|[毫厘微千]?米|度|牛|圈|帧|弧度|周期|千克|分钟|小时|条|组|台|轴|步|倍|轮|段|趟)'
)
_SYNTAX = {
    'control': {
        **_COMMON,
        **_AXIS_END,
        'sample': (
            rf'输入\s+{_SIGNAL}\s*在周期\s*(?P<tick>{_UINT})\s*采样值\s*=\s*'
            rf'(?P<value>真|假|-?{_N})'
        ),
        'branch': (
            rf'任务\s+(?P<task>{_ID})\s*第\s*(?P<index>{_UINT})\s*次判断在周期\s*'
            rf'(?P<tick>{_UINT})\s*读取\s+{_SIGNAL}\s*为(?P<state>真|假)走\s+(?P<branch>then|else)'
        ),
        'rises': rf'输出\s+{_SIGNAL}\s*上升沿\s*=\s*(?P<count>{_UINT})\s*次',
        'pulse': (
            rf'输出\s+{_SIGNAL}\s*完整脉冲\s*=\s*(?P<count>{_UINT})\s*次，最短高电平{_MIN}秒'
        ),
        'first_high': rf'输出\s+{_SIGNAL}\s*首次置位{_MAX}秒',
        'final': rf'输出\s+{_SIGNAL}\s*末态为(?P<state>真|假)',
        'axis_window': (
            rf'{_AXIS}在\[\s*(?P<start>{_N})\s*,\s*(?P<end>{_N})\s*\]秒内到达{_TARGET}{_UNIT}'
        ),
    },
    'dynamics': {
        **_COMMON,
        'pickup': rf'物料初始中心距\s*{_XYZ}{_MAX}米',
        'transfer': rf'横移水平净位移{_MIN}米',
        'landing': rf'落稳阶段物料中心距\s*{_XYZ}{_MAX}米',
        'slip': rf'夹持阶段最大偏移{_MAX}米',
        'normal': rf'夹持阶段单指最小法向力{_MIN}牛',
        'lift': rf'横移最小抬升{_MIN}米',
        'friction': rf'横移双指最小向上摩擦力{_MIN}牛',
    },
    'topology': {
        **_COMMON,
        **_AXIS_END,
        'connections': rf'连接数\s*=\s*(?P<count>{_UINT})',
        'cycles': rf'独立回路数\s*=\s*(?P<count>{_UINT})',
        'stroke': rf'{_AXIS}行程{_MIN}{_UNIT}',
        'ratio': rf'{_AXIS}相对\s+(?P<input>{_ID})\s*输出比\s*={_TARGET}',
        'closure': rf'闭环帧点和中点位置误差{_MAX}米',
        'rotation': rf'闭环帧点和中点角误差{_MAX}弧度',
    },
}


def _parse(domain, text, line):
    for kind, pattern in _SYNTAX[domain].items():
        m = re.fullmatch(pattern, text)
        if not m:
            continue
        args = m.groupdict()
        for key, value in args.items():
            if key in ('tick', 'index', 'count'):
                args[key] = int(value)
            elif key in ('state', 'value') and value in ('真', '假'):
                args[key] = value == '真'
            elif key not in ('axis', 'input', 'task', 'signal', 'unit', 'branch'):
                require(len(value.lstrip('-0').replace('.', '')) <= 15, f'第 {line} 行数值过长')
                args[key] = float(value)
        require(args.get('index', 1) > 0, f'第 {line} 行序号从 1 开始')
        require(args.get('start', 0) <= args.get('end', 0), f'第 {line} 行时间窗倒置')
        if kind == 'pulse':
            require(args['count'] > 0, f'第 {line} 行完整脉冲数须为正')
        if kind == 'ratio':
            require(args['axis'] != args['input'], f'第 {line} 行输入与输出须为不同轴')
        return kind, args
    raise ValueError(f'第 {line} 行不是 {domain} 支持的单项断言 {text[:120]}')


def _json(blob):
    data = json.loads(blob, object_pairs_hook=unique)
    encode(data)  # Reject non-finite numbers before comparing or reporting values.
    return data


def index(source):
    """Build the optional citation file for a strict suite. _compile still validates every line."""
    lines = source.decode('utf-8-sig').splitlines()
    require(lines and lines[0].startswith('领域：'), '缺少领域')
    rows = []
    for n, raw in enumerate(lines[1:], 2):
        m = re.match(rf'验收\s+({_ID})\s*[：:]', raw.strip())
        if m:
            rows.append({'id': m[1], 'line': n, 'source': raw})
    return {'version': 1, 'domain': lines[0][3:], 'requirements': rows}


def _compile(source, rules_text):
    require(isinstance(rules_text, str), '缺少规则原文')
    rules = _json(rules_text.removeprefix('\ufeff'))
    require(
        isinstance(rules, dict) and set(rules) == {'version', 'domain', 'requirements'},
        '规则只含 version、domain、requirements',
    )
    domain, citations = rules['domain'], rules['requirements']
    require(type(rules['version']) is int and rules['version'] == 1, '规则版本须为整数 1')
    require(isinstance(domain, str) and domain in _SYNTAX, '领域须为 control、dynamics 或 topology')
    require(isinstance(citations, list) and 1 <= len(citations) <= 256, '需要 1 至 256 项引用')
    lines = source.decode('utf-8-sig').splitlines()
    require(lines and lines[0] == f'领域：{domain}', '题面首行须与规则领域一致')
    rows, manual, ids = [], [], set()
    for n, raw in enumerate(lines[1:], 2):
        text = raw.strip()
        if not text:
            continue
        if not text.startswith('验收'):
            # Never silently demote an unsupported quantitative requirement to prose.
            require(
                not text.startswith('领域')
                and not any(c.isdigit() for c in text)
                and not _QUANTITY.search(text),
                f'第 {n} 行领域重复或含未编译的量化条件，请拆为受控验收行',
            )
            manual.append({'line': n, 'text': raw})
            continue
        m = re.fullmatch(rf'验收\s+({_ID})\s*[：:]\s*(.+?)。?', text)
        require(m, f'第 {n} 行缺少合法编号或断言')
        rid, clause = m.groups()
        require(rid not in ids, f'验收编号重复 {rid}')
        ids.add(rid)
        kind, args = _parse(domain, clause, n)
        rows.append({'id': rid, 'line': n, 'source': raw, 'kind': kind, 'expected': args})
    # Derive the complete index from the brief before looking at the author's index.
    expected = [{k: row[k] for k in ('id', 'line', 'source')} for row in rows]
    require(
        encode(citations) == encode(expected),
        '原题引用不符，请逐行按序列出 id、line、source，禁止增删或改写判据',
    )
    body = {
        'version': 1,
        'domain': domain,
        'brief_sha256': sha(source),
        'rules_text': rules_text,
        'rules_sha256': sha(rules_text.encode()),
        'compiled_sha256': sha(encode(rows)),
        'requirements': rows,
        'uncovered': manual,
    }
    return dict(body, fingerprint=sha(encode(body)))


def _scope(data):
    manual = data['uncovered']
    return {
        'domain': data['domain'],
        'brief_sha256': data['brief_sha256'],
        'rules_sha256': data['rules_sha256'],
        'compiled_sha256': data['compiled_sha256'],
        'fingerprint': data['fingerprint'],
        'scope_complete': not manual,
        'uncovered': manual,
        'coverage': {'covered': [r['id'] for r in data['requirements']], 'manual': manual},
    }


def freeze(brief: Path, rules: Path, out: Path) -> dict:
    """Compile the entire original brief without access to any candidate or evidence."""
    data = _compile(brief.read_bytes(), rules.read_bytes().decode('utf-8'))
    out.parent.mkdir(parents=True, exist_ok=True)
    put(out, data)
    return dict(
        ok=True,
        status='frozen',
        contract=str(out),
        version=1,
        requirements=data['requirements'],
        **_scope(data),
    )


def _replay(domain, plan, directory, source, *, extra=(), read_failed=False):
    require(directory.is_dir() and not directory.is_symlink(), '需使用原始实测目录')
    if domain == 'control':
        from .feedback import audit
    elif domain == 'dynamics':
        from .dynamics import audit
    else:
        from .topology import audit

        path = directory / 'manifest.json'
        require(path.is_file() and not path.is_symlink(), '拓扑清单缺失或为链接')
        manifest = path.read_bytes()
    proof = audit(plan, directory)
    require(proof.get('reproduced') is True, '专项复验未完成')
    key = 'fingerprint' if domain == 'topology' else 'plan'
    require(proof[key] == sha(source) and plan.read_bytes() == source, '专项复验期间原规划改变')
    # Strict control probes and complete failed transfer trials may need the raw
    # observations for diagnosis. Never infer success from their availability.
    if not proof['ok'] and not (read_failed and domain in ('control', 'dynamics')):
        return proof, {}, {}
    if domain == 'topology':
        require(
            proof['archived_replay'] and path.read_bytes() == manifest,
            '归档轨迹未重放或重放期间清单改变',
        )
        hashes = _json(manifest)['files']
    else:
        hashes = proof['files']
    evidence, used = {}, {}
    names = {
        'control': ('trace.json', 'samples.json', 'resolved.json'),
        'dynamics': ('trace.jsonl',),
        'topology': ('trace.json',),
    }
    for name in (*names[domain], *extra):
        blob = (directory / name).read_bytes()
        used[name] = sha(blob)
        require(used[name] == hashes[name], f'复验后证据改变 {name}')
        # The domain audit already reproduced these exact bytes, including finite numbers.
        evidence[name] = (
            [json.loads(line) for line in blob.splitlines()]
            if name.endswith('.jsonl')
            else json.loads(blob)
        )
    return proof, evidence, used


def _measure(rows, measure):
    for row in rows:
        try:
            ok, actual = measure(row['kind'], row['expected'])
            yield dict(row, ok=ok, actual=actual)
        except (ValueError, KeyError, IndexError, ArithmeticError) as exc:
            yield dict(row, ok=False, detail=f'缺少所需实测或对象不适用 {exc}')


def judge(brief: Path, contract: Path, plan: Path, directory: Path, *, fingerprint: str) -> dict:
    """Independently bind the contract, then gate raw scoring on a complete domain replay."""
    result = {
        'ok': False,
        'reproduced': False,
        'plan_ok': None,
        'scope_complete': False,
        'results': [],
    }
    try:
        require(
            isinstance(fingerprint, str) and re.fullmatch('[0-9a-fA-F]{64}', fingerprint),
            '须传入独立留存的 64 位十六进制指纹',
        )
        saved = _json(contract.read_bytes())
        require(isinstance(saved, dict), '无效合同')
        data = _compile(brief.read_bytes(), saved.get('rules_text'))
        require(encode(data) == encode(saved), '原题字节、规则或编译结果与冻结合同不符')
        require(data['fingerprint'] == fingerprint.lower(), '与外部留存指纹不符')
    except (ValueError, OSError, RecursionError) as exc:
        return dict(
            result, status='invalid_contract', first_unmet={'code': 'contract', 'detail': str(exc)}
        )
    result.update(_scope(data))
    try:
        source = plan.read_bytes()
        raw = _json(source)
        result['plan_sha256'] = sha(source)
        proof, evidence, hashes = _replay(data['domain'], plan, directory, source)
        if not proof['ok']:
            return dict(
                result,
                status='project_failed',
                plan_ok=False,
                reproduced=True,
                first_unmet=proof['first_unmet'],
            )
        measure = challenge_metrics.reader(data['domain'], raw, evidence)
    except (
        ValueError,
        OSError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        RuntimeError,
        ArithmeticError,
        ImportError,
    ) as exc:
        return dict(
            result, status='unreproduced', first_unmet={'code': 'audit', 'detail': str(exc)}
        )
    result.update(
        reproduced=True,
        plan_ok=True,
        evidence_sha256=hashes,
        trace_sha256=hashes.get('trace.json', hashes.get('trace.jsonl')),
    )
    result['results'].extend(_measure(data['requirements'], measure))
    failed = next((r for r in result['results'] if not r['ok']), None)
    if failed:
        return dict(
            result,
            status='requirements_failed',
            first_unmet=dict(
                failed,
                code='requirement',
                detail=failed.get('detail', f'原题第 {failed["line"]} 行未满足'),
            ),
        )
    status = 'requirements_passed' if result['scope_complete'] else 'covered_passed'
    return dict(result, ok=True, status=status)
