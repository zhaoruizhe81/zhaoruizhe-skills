"""题面来源、可见性和块引用。合成活动只存在于内存中。"""
from __future__ import annotations

import pkt_core
from pkt_compose.pka import Activity
from pkt_compose.pka_pages import extract


def _activity(sections, snapshot=''):
    xml = (f'<PACKETTRACER5_ACTIVITY><VERSION>8.2</VERSION>'
           f'<PACKETTRACER5><NETWORK><DEVICES/><LINKS/></NETWORK>{snapshot}</PACKETTRACER5>'
           f'{sections}</PACKETTRACER5_ACTIVITY>')
    return Activity(pkt_core.encode_bytes(xml.encode(), 'pkt'))


def _extract(*bodies):
    pages = ''.join(f'<PAGE><![CDATA[{body}]]></PAGE>' for body in bodies)
    return extract(_activity(f'<ACTIVITY><INSTRUCTIONS>{pages}</INSTRUCTIONS></ACTIVITY>'))


def test_pka_pages_only_direct_sources_and_byte_offsets(tmp):
    decoy = '<INSTRUCTIONS><PAGE>Task 90: elsewhere</PAGE></INSTRUCTIONS>'
    activity = _activity(f'''
        <COMPARISONS>{decoy}</COMPARISONS>
        <INSTRUCTIONS><PAGE>甲</PAGE><GROUP><PAGE>Task 91: nested</PAGE></GROUP></INSTRUCTIONS>
        <ACTIVITY><PAGE>Task 92: sibling</PAGE><FEEDBACK>{decoy}</FEEDBACK>
          <INSTRUCTIONS><PAGE label="unused">乙</PAGE>Task 93: tail<PAGE/></INSTRUCTIONS>
        </ACTIVITY>
        <UNKNOWN><ACTIVITY>{decoy}</ACTIVITY></UNKNOWN>
        <INSTRUCTIONS><PAGE>丙</PAGE></INSTRUCTIONS>''', snapshot=decoy)
    before = activity.xml
    result = extract(activity)
    assert not result['tasks'] and not result['steps']
    assert [b['text'] for b in result['blocks']] == ['甲', '乙', '丙']
    assert [b['id'] for b in result['blocks']] == ['p1-b1', 'p2-b1', 'p4-b1']
    assert [p['page'] for p in result['pages']] == [1, 2, 3, 4]
    for page in result['pages']:
        node = activity.elements[page['node']]
        assert node.tag == 'PAGE' and before[page['start']:page['end']] == activity.raw(node)
    assert activity.xml == before and extract(activity) == result
    assert extract(_activity('', snapshot=decoy)) == dict(pages=[], tasks=[], steps=[], blocks=[])


def test_pka_pages_labels_repeated_numbers_and_continuation(tmp):
    result = _extract(
        '<h2>任<b>务</b>&nbsp;01：检查<span>端口</span></h2><h3>步骤 1. 读取</h3><p>开始</p>',
        '仍属上一页\nStep 1: Read again\n查看步骤 1。\n任务 01：第二组\n步骤 1、复查',
        '<p>PART II – Finish</p><p>Step 2.1: Check</p><h3>Task A: Test</h3><h4>STEP 一：结束</h4>')
    tasks, steps, blocks = result['tasks'], result['steps'], result['blocks']
    assert tasks[0] == dict(id='t1', number='01', title='检查端口', page=1, block='p1-b1')
    assert steps[1] == dict(id='t1-s2', task='t1', number='1', title='Read again', page=2, block='p2-b2')
    assert [(t['id'], t['number']) for t in tasks] == [('t1', '01'), ('t2', '01'), ('t3', 'II'), ('t4', 'A')]
    assert [(s['id'], s['number']) for s in steps] == [
        ('t1-s1', '1'), ('t1-s2', '1'), ('t2-s1', '1'), ('t3-s1', '2.1'), ('t4-s1', '一')]
    assert blocks[0]['text'] == '任务 01：检查端口'
    assert blocks[3] == dict(id='p2-b1', page=2, kind='text', text='仍属上一页', task='t1', step='t1-s1')
    index = {b['id']: b for b in blocks}
    assert len(index) == len(blocks)
    for heading in tasks + steps:
        block = index[heading['block']]
        assert block['kind'] == 'heading' and block['page'] == heading['page']
        assert block['task'] == heading.get('task', heading['id'])
        assert block['step'] == (heading['id'] if 'task' in heading else None)


def test_pka_pages_invisible_content_and_inline_text(tmp):
    result = _extract('''<html><head><title>Task 1: title</title><style>Step 8: css</style><body>
        <!-- <h2>Task 2: note</h2> --><script>Step 2: code</script><template>Task 3: template</template>
        <div hidden><div><p>Step 3: nested</p></div></div><p aria-hidden="TRUE">Task 4</p>
        <p style="color: black; DISPLAY : None !important;">Step 4</p>
        <h4 style="visibility:hidden">Step 5</h4><p style="opacity: 0.0">Task 6</p>
        <p>查<b>看</b><input hidden><span style="display:none">skip</span>Fa<i>0/1</i> 的
        <b>link</b> state &amp; &#x72;ate</p><p>Steps: overview</p><p>Tasks:</p></body></html>''')
    assert [b['text'] for b in result['blocks']] == ['查看Fa0/1 的 link state & rate', 'Steps: overview', 'Tasks:']
    assert not result['tasks'] and not result['steps']


def test_pka_pages_plain_escaped_and_inline_xml(tmp):
    result = extract(_activity('''<INSTRUCTIONS>
        <PAGE>  宽度  不变 &amp; 2 &lt; 3  </PAGE>
        <PAGE><![CDATA[尚未分组\n\n  保留缩进]]></PAGE>
        <PAGE>&lt;p&gt;A&amp;nbsp;B&amp;gt;C&lt;/p&gt;</PAGE>
        <PAGE><p>这是<b>内嵌</b>的 XML</p><p hidden="hidden">跳过</p>页尾</PAGE>
        <PAGE><!-- 注释 --></PAGE><PAGE/>
    </INSTRUCTIONS>'''))
    assert len(result['pages']) == 6
    assert [(b['kind'], b['text']) for b in result['blocks']] == [
        ('text', '  宽度  不变 & 2 < 3  '), ('text', '尚未分组'), ('text', '  保留缩进'),
        ('paragraph', 'A B>C'), ('paragraph', '这是内嵌的 XML'), ('text', '页尾')]
    assert all(b['task'] is b['step'] is None for b in result['blocks'])


def test_pka_pages_rows_and_pre_keep_command_boundaries(tmp):
    result = _extract('''<table><tr><th>Task 7: example</th><th>列<br>名</th><th>说明</th></tr>
        <tr><td><p>PC<b>0</b></p></td><td></td><td>VLAN&nbsp;10</td></tr>
        <tr><td>A<td>B<td>C</table>
        <pre>R1&gt;<b>en</b>able
R1(config)#<span>interface </span>Fa0/1<br>  description  &lt;test&gt; &amp; lab

R1#<i>show </i>run
Step 9: example</pre></pre><p>正文</p>''')
    blocks = result['blocks']
    assert [b['cells'] for b in blocks if b['kind'] == 'row'] == [
        ['Task 7: example', '列 名', '说明'], ['PC0', '', 'VLAN 10'], ['A', 'B', 'C']]
    assert [b['text'] for b in blocks if b['kind'] == 'pre'] == [
        'R1>enable', 'R1(config)#interface Fa0/1', '  description  <test> & lab', 'R1#show run', 'Step 9: example']
    assert not result['tasks'] and not result['steps']
    assert blocks[-1]['kind'] == 'paragraph' and blocks[-1]['text'] == '正文'
    assert all(('cells' in b) == (b['kind'] == 'row') for b in blocks)


def test_pka_pages_unclosed_tags_and_step_without_task(tmp):
    result = _extract('<h4>Step 3: Standalone<p>一<br>二<ul><li>第一个<li><p>第二个</p></ul><pre>R#show clock')
    assert not result['tasks']
    assert result['steps'] == [dict(id='s1', task=None, number='3', title='Standalone', page=1, block='p1-b1')]
    assert [(b['kind'], b['text']) for b in result['blocks']] == [
        ('heading', 'Step 3: Standalone'), ('paragraph', '一'), ('paragraph', '二'),
        ('item', '第一个'), ('item', '第二个'), ('pre', 'R#show clock')]
    assert all(b['step'] == 's1' and b['task'] is None for b in result['blocks'])
