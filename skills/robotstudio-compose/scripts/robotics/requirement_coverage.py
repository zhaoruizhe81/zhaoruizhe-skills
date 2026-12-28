"""Match bounded conditions in the original brief independently of citation spans."""

import re

_ID = r'[A-Za-z][A-Za-z0-9_-]{0,47}'
_DIGIT = r'[一二两三四五六七八九]'
_CHINESE = rf'(?:{_DIGIT}?十{_DIGIT}?|{_DIGIT})'
_NUMBER = rf'(?:[0-9]{{1,6}}(?:\.[0-9]{{1,12}})?|{_CHINESE})'
_SECONDS = rf'(?P<seconds>{_NUMBER})\s*秒'
_LIMIT = r'(?:不超过|不得超过|不能超过|不大于|至多|不晚于|不得晚于|不迟于|不得迟于|≤|<=)'
_ITEM = rf'(?:(?:工件\s*)?`?(?P<item>{_ID})`?\s*(?:的\s*)?)?'
_SUBJECT = rf'(?:(?:工件\s*)?`?(?P<subject>{_ID})`?\s*(?:必须|须|应|需)?[在于]\s*)?'
_ORDINAL = rf'(?P<ordinal>第\s*(?P<index>[0-9]{{1,6}}|{_CHINESE})\s*次|首次)'
_RELEASE = rf'{_ITEM}{_ORDINAL}\s*释放'
_BEFORE = r'(?<![0-9.+-一二两三四五六七八九十])'
_BY = rf'{_RELEASE}\s*(?:的?(?:完成|截止)?(?:时间|时刻)\s*)?(?:(?:必须|须|应|需)\s*)?'
_PATTERNS = (
    ('duration', rf'总(?:时长|用时|耗时|时间)\s*{_LIMIT}\s*{_SECONDS}'),
    ('duration', rf'{_BEFORE}{_SECONDS}\s*(?:内\s*完成转运|内?完工|内(?=(?:无碰撞)?回到))'),
    ('release_deadline', rf'{_SUBJECT}{_BEFORE}{_SECONDS}\s*内\s*(?:完成\s*)?{_RELEASE}'),
    ('release_deadline', rf'{_BY}{_LIMIT}\s*第?\s*{_SECONDS}'),
    ('release_deadline', rf'{_BY}在\s*{_SECONDS}\s*内(?:完成)?'),
    ('release_deadline', rf'{_RELEASE}\s*的?截止(?:时间|时刻)\s*(?:为|[：:])\s*{_SECONDS}'),
    ('signal', rf'信号\s*`?(?P<signal>{_ID})`?\s*末态为(?P<value>[真假])'),
)


def _number(text):
    if text[0].isascii():
        return float(text) if '.' in text else int(text)
    digits = '零一二三四五六七八九'
    tens, ten, units = text.replace('两', '二').partition('十')
    if not ten:
        return digits.index(tens)
    return 10 * digits.index(tens or '一') + digits.index(units or '零')


def _conditions(line):
    for kind, pattern in _PATTERNS:
        for match in re.finditer(pattern, line):
            start = match.start()
            fields = match.groupdict()
            if kind == 'signal':
                expected = {'signal': fields['signal'], 'value': fields['value'] == '真'}
            else:
                expected = {'maximum': _number(fields['seconds'])}
                if kind == 'release_deadline':
                    expected['index'] = _number(fields['index'] or '1')
                    subject, item = fields.get('subject'), fields['item']
                    # A robot named before the deadline is not the released item.
                    actor = line[:start].rstrip().endswith(('机器人', '机械臂', '桁架'))
                    if subject and (item or actor):
                        start = match.start('seconds')
                    elif actor and item and match.start('ordinal') < match.start('seconds'):
                        start, item = match.start('ordinal'), None
                    elif subject:
                        item = subject
                    if item:
                        expected['item'] = item
            yield start, match.end(), kind, expected


def _manual(text):
    # Only discard connective words left between recognized predicates.
    text = text.strip(' \t。；，、！？,;')
    if re.fullmatch(r'(?:并且|而且|同时|且|并)?(?:转运|必须|须|应)?在?', text):
        return ''
    return text


def assess_coverage(lines, rows, inline, spans, gaps):
    """Derive a report only. Never add inferred rules to the signed v1 payload."""
    atoms, manual, issues = [], [], []
    matched, relevant, reported = set(), set(), set()
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        if n in inline:
            row = inline[n]
            values = {k: v for k, v in row.items() if k not in ('line', 'id', 'source', 'kind')}
            start = line.index(row['source'])
            conditions = [(start, start + len(row['source']), row['kind'], values)]
        else:
            conditions = sorted(_conditions(line), key=lambda c: c[:2])
            if not conditions and not spans[n - 1] and re.match(r'^\s*#+\s', line):
                continue

        cursor = 0
        for start, end, kind, values in conditions:
            text = _manual(line[cursor:start])
            if text:
                manual.append({'line': n, 'text': text})
            cursor = max(cursor, end)
            cited = [r for a, b, r in spans[n - 1] if a <= start and end <= b]
            candidates = [r for r in cited if r['kind'] == kind]
            covered = [r['id'] for r in candidates if all(r.get(k) == v for k, v in values.items())]
            relevant.update(r['id'] for r in candidates)
            matched.update(covered)
            atom = {
                'line': n,
                'column': start + 1,
                'source': line[start:end],
                'kind': kind,
                'expected': values,
                'cited_by': [r['id'] for r in cited],
                'covered_by': covered,
            }
            atoms.append(atom)
            if not covered:
                reported.update(r['id'] for r in candidates)
                code = 'condition_mismatch' if candidates else 'condition_missing'
                why = '规则参数与原文不符' if candidates else '缺少对应的可执行规则'
                issues.append(dict(atom, code=code, detail=f'第 {n} 行 {kind} {why}'))
        text = _manual(line[cursor:]) if conditions else line.strip()
        if text:
            manual.append({'line': n, 'text': text})

    # A correct rule cannot vouch for a second, contradictory binding on the same quote.
    for row in rows:
        rid = row['id']
        if rid in matched or rid in reported:
            continue
        if rid not in relevant and row['kind'] != 'release_deadline':
            continue
        issues.append(
            {
                'code': 'condition_mismatch',
                'id': rid,
                'line': row['line'],
                'source': row['source'],
                'kind': row['kind'],
                'detail': f'{rid} 未匹配引文中的同类条件与参数',
            }
        )

    # A pair of short quotes can leave just a conjunction between two covered conditions.
    atom_lines = {atom['line'] for atom in atoms}
    uncovered = [g for g in gaps if g['line'] not in atom_lines or _manual(g['text'])]
    for issue in issues:
        if not any(g['line'] == issue['line'] and issue['source'] in g['text'] for g in uncovered):
            uncovered.append({'line': issue['line'], 'text': issue['source']})
    return {
        'scope_complete': bool(atoms) and not (issues or manual or uncovered),
        'uncovered': uncovered,
        'coverage': {'atoms': atoms, 'issues': issues, 'manual': manual, 'citation_gaps': gaps},
    }
