"""活动题面到可追溯的目标状态。只读取说明页，不解释快照角色或评分规则。"""
from __future__ import annotations

from collections import defaultdict
import re

from . import pka_ios, pka_pages, pka_prose
from .pka_targets import reduce_events


_PRIVATE = re.compile(r'口令|密码|密钥|凭据|(?<![a-z])(?:pass(?:word|phrase|wd)?|secret|key|community|psk|token)(?![a-z])', re.I)
_REVIEW = {
    'no-instructions': '没有读到可见的说明文字',
    'no-requirements': '没有识别到可用的要求',
    'unparsed-task': '任务中没有可识别的操作或检查',
    'unparsed-step': '这一步缺少可识别的操作或检查',
    'unparsed-instruction': '这段文字没有可靠的结构化解释',
    'unrecognized-command': '命令或命令上下文待确认',
    'missing-context': '缺少设备或配置范围',
    'invalid-address-row': '表格中的地址、前缀或网关不完整或无效',
    'unmapped-address-row': '缺少可辨认的地址表头',
    'invalid-host-address': '终端地址、掩码或网关待确认',
    'ambiguous-port-membership': '端口与 VLAN 的对应关系待确认',
    'ambiguous-removal': '撤销操作的接口或原值待确认',
    'removal-mismatch': '撤销的对象与原设置不同',
    'ambiguous-connection': '接线两端未确定',
    'temporary-without-restoration': '题面只说明临时接线，未明确最终接线',
    'negated-instruction': '否定指令没有给出可采用的最终设置',
    'conflicting-requirements': '同一项的题面依据有冲突，已留出待确认',
}
_CHANGE = re.compile(r'^(?:配置(?!文件)|设置|创建|启用|禁用|添加|(?:please\s+)?'
                     r'(?:configure|set|create|assign|remove|enable|disable)\b)', re.I)
_DIRECTIVE = re.compile(r'^(?:请(?!注意)|务必|必须|(?:please\s+)?enter\b)', re.I)
_MODE_STEP = re.compile(r'特权(?:执行)?模式|进入全局配置模式|\benable\b|\bconfigure terminal\b|privileged exec', re.I)
_FOLLOWUP = re.compile(r'(?:[。，,；;]\s*(?:还要|另请|同时|另外|此外|然后|并且|再)|\band\s+(?:then\s+)?)'
                       r'\s*(?:配置|启用|禁用|创建|configure\b|enable\b|create\b)', re.I)


def _visible(text):
    # 不为口令生成可离线比对的摘要。授权使用者可按块号回到原题查看。
    if _PRIVATE.search(text):
        return '〔认证要求，详见原题〕'
    return text


def _index(document, events, review):
    by_block = {b['id']: b for b in document['blocks']}
    by_step = defaultdict(list)
    for i, event in enumerate(events, 1):
        block = by_block[event['block']]
        event.update(id=f'e{i}', page=block['page'], task=block['task'], step=block['step'])
        by_step[block['step']].append(event)
    for label in document['tasks'] + document['steps']:
        title = label['title']
        if not re.fullmatch(r'设置(?:访问|命令模式)口令。?', title):
            label['title'] = _visible(title)
    covered_tasks = {s['task'] for s in document['steps']} | {e['task'] for e in events}
    for task in document['tasks']:
        if task['id'] not in covered_tasks:
            review.append(dict(code='unparsed-task', block=task['block']))
    for step in document['steps']:
        entries = by_step[step['id']]
        step['events'] = [e['id'] for e in entries]
        types = {e['op'] for e in entries}
        if (not types or (types == {'navigate'} and not _MODE_STEP.search(step['title']))
                or (_CHANGE.match(step['title']) and types <= {'navigate', 'check', 'show'})):
            review.append(dict(code='unparsed-step', block=step['block']))
    if not by_block:
        review.append(dict(code='no-instructions', block=None))
    elif not events or (not document['steps'] and all(e['op'] == 'navigate' for e in events)):
        review.append(dict(code='no-requirements', block=next(iter(by_block))))

    # 原题中的整段示例回显只保留定位。不要把示例设备的默认值当成要求。
    used = {event['block'] for event in events if event['op'] != 'unknown'}
    used.update(ref for event in events for ref in event.get('mentions', []))
    flagged = {issue['block'] for issue in review}
    task_titles = {task['title'] for task in document['tasks']}
    for block in by_block.values():
        text = block.pop('text')
        block.pop('cells', None)
        if block['kind'] not in ('pre', 'row') or block['id'] in used:
            block['text'] = _visible(text)
        if (not events or block['id'] in flagged or block['kind'] not in ('paragraph', 'text', 'item')
                or (block['step'] and not by_step[block['step']]) or (not block['step'] and text in task_titles)):
            continue
        if (_FOLLOWUP.search(text) or (block['id'] not in used and (_DIRECTIVE.match(text) or _CHANGE.match(text)))):
            review.append(dict(code='unparsed-instruction', block=block['id']))


def analyze(activity) -> dict:
    """返回版本化的离线模型。UNKNOWN 仍有可用的已识别信息和逐项依据。"""
    document = pka_pages.extract(activity)
    blocks, review = document['blocks'], []
    addresses = pka_prose.address_table(blocks, review)
    device = pka_prose.switch_name(addresses, blocks)
    commands = pka_ios.parse(blocks, device=device)
    events = pka_prose.instructions(blocks, addresses, device, commands, review, document['steps'])
    _index(document, events, review)
    result = reduce_events(events, review)
    for item in review:
        item['reason'] = _REVIEW[item['code']]
    summary = {key: len(document[key]) for key in ('pages', 'tasks', 'steps')}
    summary.update({k: len(items) for k, items in result['final'].items()})
    summary.update(addresses=len(addresses), temporary=len(result['temporary']),
                   saves=len(result['saves']), checks=len(result['checks']),
                   operations=len(result['operations']), review=len(review))
    return dict(schema=1, kind='activity-requirements', source=activity.identity(), summary=summary,
                ok=not review, status='UNKNOWN' if review else 'PASS', addresses=addresses,
                **document, events=events, **result, review=review)


_LABELS = {
    'hostname': '主机名', 'password': '登录口令', 'enable_secret': '特权口令', 'login': '登录检查',
    'vlan': '创建 VLAN', 'ipv4': 'IPv4 地址', 'enabled': '接口启用', 'access_vlan': '接入 VLAN',
    'default_gateway': '默认网关', 'mode': '端口模式', 'port_security': '端口安全',
    'port_security.maximum': '最大安全地址数', 'port_security.sticky': 'Sticky 学习',
    'port_security.violation': '违规动作', 'peer': '接线对端', 'speed': '指定速率', 'duplex': '指定双工',
}
_OPS = {'navigate': '模式切换', 'set': '设置', 'remove': '撤销', 'save': '保存', 'reset': '清除配置',
        'reload': '重载', 'stage': '暂不接线', 'check': '连通性检查', 'clear': '清表', 'declare': '地址表',
        'unknown': '待确认'}
_CONDITIONS = {'mac_table_empty': 'MAC 地址表为空时', 'mac_table_unchanged': 'MAC 地址表没有变化时'}


def _cell(value):
    if isinstance(value, dict) and value.get('sensitive'):
        return '按原题设置（已隐去）'
    if isinstance(value, bool):
        return '是' if value else '否'
    if value is None:
        return '—'
    return re.sub(r'([\\`*_|<>\[\]])', r'\\\1', ' '.join(str(value).split()))


def markdown(model):
    """阅读版保留来源块号，详细事件及各保存点包含的值见同名 JSON。"""
    summary = model['summary']
    events = {e['id']: e for e in model['events']}
    steps = {s['id']: s for s in model['steps']}
    tasks = {t['id']: t for t in model['tasks']}
    blocks = {b['id']: b for b in model['blocks']}

    def origin(block):
        if not block:
            return '整份活动'
        source = blocks[block]
        task, step = tasks.get(source['task']), steps.get(source['step'])
        return ' · '.join([f"第 {source['page']} 页"] +
                          ([f"任务 {task['number']}"] if task else []) +
                          ([f"步骤 {step['number']}"] if step else []) + [block])

    def describe(event):
        scope = event['scope']
        place = '全局' if scope == 'global' else scope.partition(':')[2]
        if scope.startswith('vlan:'):
            place = 'VLAN ' + place
        label = _LABELS.get(event['field'], event['field'].replace('static_mac.', '静态 MAC '))
        return f"{event['device']} · {place} · {label}"

    lines = ['# Packet Tracer 活动目标', '',
             f"活动版本 {model['source']['version']}，共 {summary['pages']} 页、{summary['tasks']} 个任务、"
             f"{summary['steps']} 步，{summary['review']} 项待确认。以下为题面要求，未执行操作或评分。", '',
             f"原稿 SHA-256 `{model['source']['sha256']}`"]

    def table(title, columns, rows):
        lines.extend(['', '## ' + title, ''])
        if not rows:
            lines.append('未提取到对应条目。')
            return
        lines.extend(['| ' + ' | '.join(columns) + ' |', '|' + '---|' * len(columns)])
        for values in rows:
            lines.append('| ' + ' | '.join(_cell(v) for v in values) + ' |')

    final = model['final']
    table('最终配置和接线', ['设备与项目', '目标', '题面依据'], [
        (describe(row), row['value'], origin(events[row['event']]['block']))
        for row in final['configuration'] + final['connections']])
    if final['absent']:
        table('最终应撤销的配置', ['设备与项目', '撤销依据'], [
            (describe(row), origin(events[row['event']]['block'])) for row in final['absent']])
    rows = []
    for item in model['temporary']:
        before, after = events[item['event']], events[item['until']]
        end = '撤销' if after['op'] == 'remove' else '重载' if after['op'] == 'reload' else after['value']
        rows.append((describe(before), before['value'], end, origin(before['block']), origin(after['block'])))
    table('仅在实验过程中使用的值', ['项目', '临时值', '随后', '设置依据', '变化依据'], rows)
    if model['operations']:
        rows = []
        for key in model['operations']:
            item = events[key]
            what = item['value'] if item['op'] != 'stage' else '暂不连接 ' + item['value']
            rows.append((item['device'], what, origin(item['block'])))
        table('过程操作（不写入最终配置）', ['设备', '题面操作', '出处'], rows)
    if model['persistence'] or model['saves']:
        lines.extend(['', '## 题面要求的保存时点', ''])
        for save in model['saves']:
            lines.append(f"- {_cell(save['device'])} 的保存指令见 {origin(events[save['event']]['block'])}。")
        for record in model['persistence']:
            pending = record['not_confirmed_saved']
            if pending:
                lines.extend(['', '以下运行配置未见后续保存指令。需要另行核对启动配置。', ''])
                for key in pending:
                    lines.append('- ' + _cell(describe(events[key])) + '，见 ' + origin(events[key]['block']) + '。')
    rows = []
    for item in events.values():
        if item['field'] != 'ping' or item['op'] != 'check':
            continue
        value = item['value']
        expect = {'allow': '可达', 'deny': '不通', 'observe': '观察结果'}[value['expect']]
        when = _CONDITIONS.get(value.get('condition'), '按需检查' if value['conditional'] else '按步骤执行')
        if value.get('recheck') == 'mac_table':
            expect += '，随后复查 MAC 地址表'
        rows.append((item['device'], value['ip'] or value['target'], when, expect,
                     origin(item['block']) + ('，另见 ' + item['support'] if 'support' in item else '')))
    if rows:
        table('按实验阶段检查连通性', ['源', '目的', '何时执行', '预期与复查', '题面依据'], rows)
    if model['review']:
        table('待确认', ['原因', '位置'], [(i['reason'], '，'.join(dict.fromkeys(
            origin(b) for b in [i['block'], *i.get('related', [])]))) for i in model['review']])
    if steps:
        def action(e):
            if e['op'] == 'show':
                prefix = f"{e['device']} · " if e['device'] and e['value'].startswith('ipconfig') else ''
                return prefix + e['value']
            if e['field'] == 'ping' and e['value'].get('recheck') == 'mac_table':
                return '查表、按需 ping 并复查'
            return _OPS[e['op']]

        def step_actions(step):
            items = [events[key] for key in step['events']]
            actions = dict.fromkeys(action(e) for e in items if e['op'] != 'navigate' or len(items) == 1)
            return '、'.join(actions) or '待确认'

        table('步骤索引', ['位置', '题面步骤', '操作与检查'], [
            (origin(s['block']), s['title'], step_actions(s)) for s in steps.values()])
    return '\n'.join(lines) + '\n'
