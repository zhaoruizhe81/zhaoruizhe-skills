import os
import sys
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import rapid
from actions import compile_actions
from planning import bind_tasks, load


def archive(files):
    data = BytesIO()
    with ZipFile(data, 'w') as z:
        for name, text in files.items():
            z.writestr(name, text)
    return data


def copy_target(package, module, source, dest):
    """Change only the destination initializer, preserving its name and every move."""
    with ZipFile(package) as z:
        files = {n:z.read(n) for n in z.namelist()}
    rows = files[module].splitlines()

    def declaration(name):
        row, = (line for line in rows if b'jointtarget '+name.encode()+b' ' in line)
        return row

    old = declaration(dest)
    new = old.partition(b':=')[0] + b':=' + declaration(source).partition(b':=')[2]
    if new == old:
        raise AssertionError('Expected distinct source and destination')
    files[module] = files[module].replace(old, new, 1)
    return archive(files)


PIM = '''<PIMDocument SaveVersion="6.8.0"><Objects>
<SimulationRoot ID="1"><ActiveConfiguration ID="2"/></SimulationRoot>
<SimulationConfiguration ID="2"><ControllerConfigurations><ObjectRef ID="4"/></ControllerConfigurations></SimulationConfiguration>
<IRC5Controller ID="3"><SystemPath Value="Systems/PickVC"/><UniqueId Value="uid"/></IRC5Controller>
<ControllerSimulationConfiguration ID="4"><ControllerId Value="uid"/><Parent ID="2"/>
<AutoStartProgram Value="true"/><TaskConfigurations><ObjectRef ID="5"/></TaskConfigurations></ControllerSimulationConfiguration>
<TaskSimulationConfiguration ID="5"><Parent ID="4"/><_active Value="true"/>
<_taskName Value="T_ROB1"/><_entryPoint Value="PickMain"/></TaskSimulationConfiguration>
</Objects></PIMDocument>'''
VC = 'Backups/PickVC/'
INFO = VC+'BACKINFO/backinfo.txt'
SYS = VC+'SYSPAR/SYS.cfg'
EIO = VC+'SYSPAR/EIO.cfg'
MOD = VC+'RAPID/TASK1/PROGMOD/Cell.mod'
BODY = r'''WaitDI diPart,1\MaxTime:=2.05;
    MoveAbsJ j1,v500,fine,tSuction;
    MoveL CalcRobT(j2,tSuction),v150,fine,tSuction;
    SetDO doVac,1; WaitTime 0.150; SetDO doVac,0;
    SetDO doDone,1; WaitDI diPart,0; SetDO doDone,0;'''
PROGRAM = '''MODULE Cell
    PERS tooldata tSuction := [TRUE,[[0,0,180],[1,0,0,0]],[2,[0,0,90],[1,0,0,0],0,0,0]];
    CONST jointtarget j1 := [[0,1,2,3,4,5],[9E9,9E9,9E9,9E9,9E9,9E9]];
    CONST jointtarget j2 := [[1,2,3,4,5,6],[9E9,9E9,9E9,9E9,9E9,9E9]];
    PROC main()
        TPWrite "! PROC PickMain() SetDO doVac,1; ENDPROC";
        SetDO doVac,1;
    ENDPROC
    PROC PickMain()
        ! SetDO doVac,1; ENDPROC
        '''+BODY+'''
    ENDPROC
ENDMODULE'''
EXPECTED = {'pick': [['wait','diPart',1,2050], ['joint','j1',500], ['linear','j2',150],
                     ['set','doVac',1], ['delay',150], ['set','doVac',0], ['set','doDone',1],
                     ['wait','diPart',0], ['set','doDone',0]]}


def single_files():
    return {
        'PIM.xml': PIM,
        VC+'system.xml': '<SystemProperties><SystemName>PickVC</SystemName></SystemProperties>',
        INFO: '>>TASK1: (T_ROB1,,)\r\nPROGMOD\\Cell.mod @ \r\n>>EOF:\r\n',
        SYS: 'SYS:CFG_1.0:6:0::\n#\nCAB_TASKS:\n -Name "T_ROB1" -Type "NORMAL" -MotionTask\n#',
        EIO: 'EIO:CFG_1.0:6:1::\n#\nEIO_SIGNAL:\n -Name "diPart" -SignalType "DI"\n'
             ' -Name "doVac" \\\r\n -SignalType "DO" -Access "All"\n -Name "doDone" -SignalType "DO"\n',
        MOD: PROGRAM,
    }


class Programs(unittest.TestCase):
    def setUp(self):
        self.plan = {'controllers': {'pick': {'name':'PickVC', 'task':'T_ROB1', 'entry':'PickMain'}}}
        self.files = single_files()

    def package(self, body):
        return archive({**self.files, MOD: PROGRAM.replace(BODY, body)})

    def test_only_active_entry_and_case(self):
        self.assertEqual(rapid.verify_programs(self.plan, self.package(BODY), EXPECTED), EXPECTED)
        self.files[MOD] = PROGRAM.upper()
        self.files[EIO] = self.files[EIO].lower()
        self.files['PIM.xml'] = PIM.replace('PickMain', 'pickmain')
        actual = rapid.verify_programs(self.plan, archive(self.files), EXPECTED)
        self.assertEqual(actual, EXPECTED)

    def test_vacuum_removed_even_with_decoys(self):
        package = self.package(BODY.replace('SetDO doVac,1;', ''))
        self.assertEqual(rapid.read_programs(self.plan, package)['pick'], EXPECTED['pick'][:3]+EXPECTED['pick'][4:])
        with self.assertRaisesRegex(ValueError, 'PickVC.*T_ROB1.*PickMain.*4.*doVac'):
            rapid.verify_programs(self.plan, package, EXPECTED)

    def test_loop_counts_come_from_backup(self):
        loop = 'FOR n FROM 2 TO 3 DO FOR k FROM 1 TO 2 DO '+BODY+' ENDFOR ENDFOR'
        actions = rapid.read_programs(self.plan, self.package(loop))['pick']
        self.assertEqual(actions, EXPECTED['pick']*4)
        actions[0][-1] = 0
        self.assertEqual(actions[len(EXPECTED['pick'])][-1], 2050)

    def test_referenced_target_values(self):
        program = PROGRAM.replace('CONST jointtarget j1', 'PERS jointtarget J1').replace(
            '0,1,2,3,4,5', '-0.25, +1.5, 2e-2, ! axis 3\r\n .75, -4, 5.123456').replace(
            'PROC main()', 'CONST jointtarget unused := [[1,2,3,4,5,6],[9E9,9E9,9E9,9E9,9E9,9E9]]; PROC main()')
        package = archive({**self.files, MOD:program})
        self.assertEqual(rapid.verify_programs(self.plan, package, EXPECTED), EXPECTED)
        self.assertEqual(rapid.read_targets(self.plan, package), {'pick': {
            'j1': [-.25, 1.5, .02, .75, -4., 5.123456], 'j2': [1.,2.,3.,4.,5.,6.],
        }})

    def test_bad_target_declarations(self):
        for before, after in [
            ('CONST jointtarget j1', 'VAR jointtarget j1'),
            ('j1 := [[0,1,2,3,4,5],[9E9,9E9,9E9,9E9,9E9,9E9]]', 'j1'),
            ('0,1,2,3,4,5', '0,1,2,3,4'), ('0,1,2,3,4,5', '0,1,2,3,4,5,6'),
            ('0,1,2,3,4,5', '0,1,2,3,4,5+0'), ('0,1,2,3,4,5', '0,1,2,NaN,4,5'),
            ('0,1,2,3,4,5', '0,1,2,1e999,4,5'), ('[9E9,9E9,', '[9E9,'), ('[9E9,', '[0,'),
        ]:
            with self.subTest(after=after):
                self.assertIn(before, PROGRAM)
                package = archive({**self.files, MOD:PROGRAM.replace(before, after, 1)})
                with self.assertRaisesRegex(ValueError, 'PickVC/T_ROB1/PickMain.*j1'):
                    rapid.verify_programs(self.plan, package, EXPECTED)
                with self.assertRaises(ValueError):
                    rapid.read_targets(self.plan, package)

    def test_same_angles_with_different_literal_spelling(self):
        program = PROGRAM.replace('CONST jointtarget j2', 'PERS jointtarget j2').replace(
            '1,2,3,4,5,6', '-0.0,1.0,2E0,3,4.00,5')
        with self.assertRaisesRegex(ValueError, 'PickVC/T_ROB1/PickMain.*j1.*j2'):
            rapid.verify_programs(self.plan, archive({**self.files, MOD:program}), EXPECTED)

    def test_first_difference(self):
        for before, after in [
            ('j1,v500', 'j2,v500'), ('v150', 'v200'), ('2.05', '2.5'), ('0.150', '0.151'),
            ('MoveL CalcRobT(j2,tSuction)', 'MoveAbsJ j2'), ('doVac,0', 'doDone,0'),
            ('SetDO doVac,1; WaitTime 0.150;', 'WaitTime 0.150; SetDO doVac,1;'),
            ('SetDO doDone,0;', ''), ('SetDO doDone,0;', 'SetDO doDone,0; WaitTime 1;'),
        ]:
            with self.subTest(after=after), self.assertRaisesRegex(ValueError, 'PickVC.*PickMain'):
                rapid.verify_programs(self.plan, self.package(BODY.replace(before, after)), EXPECTED)
        with self.assertRaisesRegex(ValueError, '任务'):
            rapid.verify_programs(self.plan, self.package(BODY), {**EXPECTED, 'spray': []})

    def test_legacy_names_are_positional(self):
        old = PROGRAM.replace('j1', 'jPickClear').replace('j2', 'jPick')
        result = rapid.verify_programs(self.plan, archive({**self.files, MOD:old.upper()}), EXPECTED)
        self.assertEqual(result['pick'][1], ['joint','jPickClear',500])
        changed = old.replace('MoveAbsJ jPickClear,', 'MoveAbsJ jPick,')
        with self.assertRaisesRegex(ValueError, '第 2 步'):
            rapid.verify_programs(self.plan, archive({**self.files, MOD:changed}), EXPECTED)

    def test_unparsed_or_unbounded(self):
        for body in [
            'Stop; '+BODY, BODY+' RETURN;', BODY.rstrip(';'), 'IF TRUE THEN '+BODY+' ENDIF',
            'TPWrite "SetDO doVac,1;";', 'FOR n FROM 1 TO count DO '+BODY+' ENDFOR',
            'FOR diPart FROM 1 TO 2 DO '+BODY+' ENDFOR',
            'FOR n FROM 1 TO 2 DO '+BODY, BODY+' ENDFOR', 'FOR n FROM 1 TO 99999999 DO '+BODY+' ENDFOR',
            BODY.replace('2.05', '2.0001'), BODY.replace('j2,tSuction', 'j2,tOther'),
            BODY.replace('j2,', 'jMissing,'), BODY.replace('diPart,0', 'doDone,0'),
        ]:
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, 'PickMain'):
                rapid.read_programs(self.plan, self.package(body))

    def test_source_conflicts(self):
        for file, before, after in [
            ('PIM.xml','PickMain','main'), ('PIM.xml','AutoStartProgram Value="true"','AutoStartProgram Value="false"'),
            ('PIM.xml','_active Value="true"','_active Value="false"'), ('PIM.xml','T_ROB1','T_ROB2'),
            ('PIM.xml','ActiveConfiguration ID="2"','ActiveConfiguration ID="7"'),
            ('PIM.xml','</TaskSimulationConfiguration>', '<_entryPoint Value="main"/></TaskSimulationConfiguration>'),
            (VC+'system.xml','PickVC','PaintVC'),
            (INFO,'T_ROB1','T_ROB2'), (INFO,'Cell.mod','Other.mod'), (SYS,'T_ROB1','T_ROB2'),
            (MOD,'PROC PickMain()\n','LOCAL PROC PickMain()\n'),
            (MOD,'ENDMODULE','PROC pickMAIN() WaitTime 1; ENDPROC ENDMODULE'),
            (MOD,'PROC main()', 'VAR num doVac; PROC main()'),
            (MOD,'PROC main()', 'VAR speeddata v500; PROC main()'),
            (MOD,'PROC PickMain()\n','PROC Another()\n'), (EIO,'"DI"','"DO"'),
            (EIO,'"doVac"','"other"'), (EIO,'EIO_SIGNAL:', 'OTHER:'),
            (EIO,'EIO_SIGNAL:', 'EIO_SIGNAL:\n -Name "DOVAC" -SignalType "DI"'),
            (EIO,'-Access "All"','-Invert "1"'),
            (EIO,'"diPart"','"diPart" -SignalType "DO"'),
        ]:
            with self.subTest(file=file, after=after):
                self.assertIn(before, self.files[file])
                changed = {**self.files, file:self.files[file].replace(before, after, 1)}
                with self.assertRaises(ValueError):
                    rapid.read_programs(self.plan, archive(changed))

    def test_other_directories_do_not_supply_evidence(self):
        for src, dest in [(MOD, MOD.replace('TASK1','TASK2')), (MOD, VC+'HOME/Cell.mod'),
                          (EIO, VC+'HOME/EIO.cfg'), (MOD, MOD.replace('PickVC','OtherVC'))]:
            files = self.files.copy()
            files[dest] = files.pop(src)
            with self.subTest(dest=dest), self.assertRaises(ValueError):
                rapid.read_programs(self.plan, archive(files))


MOD2 = MOD.replace('TASK1','TASK2')
SHARED_SYS = '''SYS:CFG_1.0:6:0::
#
CAB_TASKS:
      -Name "T_ROB1" -Type "NORMAL" -UseMechanicalUnitGroup "rob1" -MotionTask
      -Name "T_ROB2" -Type "NORMAL" -UseMechanicalUnitGroup "rob2" -MotionTask
#
MECHANICAL_UNIT_GROUP:
      -Name "rob1" -Robot "ROB_1" -UseMotionPlanner "motion_planner_1"
      -Name "rob2" -Robot "ROB_2" -UseMotionPlanner "motion_planner_2"
#'''
PAINT = r'''WaitDI diPaint,1\MaxTime:=3.5;
    MoveAbsJ j1,v200,fine,tSpray;
    SetDO doSpray,1;
    MoveL CalcRobT(j2,tSpray),v150,fine,tSpray;
    SetDO doSpray,0; SetDO doPaintDone,1;
    WaitDI diPaint,0; SetDO doPaintDone,0;'''
SHARED = {**EXPECTED, 'spray': [
    ['wait','diPart',1,3500], ['joint','j1',200], ['set','doSpray',1], ['linear','j2',150],
    ['set','doSpray',0], ['set','doDone',1], ['wait','diPart',0], ['set','doDone',0],
]}


class SharedController(unittest.TestCase):
    def setUp(self):
        self.plan = {'controllers': {
            'pick': {'name':'PickVC', 'task':'T_ROB1', 'entry':'PickMain'},
            'spray': {'name':'PickVC', 'task':'T_ROB2', 'entry':'PaintMain'},
        }}
        files = self.files = single_files()
        # References are deliberately in the opposite order from the backup slots.
        files['PIM.xml'] = PIM.replace('<ObjectRef ID="5"/>', '<ObjectRef ID="6"/><ObjectRef ID="5"/>').replace(
            '</Objects>', '<TaskSimulationConfiguration ID="6"><Parent ID="4"/><_active Value="true"/>'
            '<_taskName Value="T_ROB2"/><_entryPoint Value="PaintMain"/></TaskSimulationConfiguration></Objects>')
        files[INFO] = files[INFO].replace('>>EOF:', '>>TASK2: (T_ROB2,,)\r\nPROGMOD\\Cell.mod @ \r\n>>EOF:')
        files[SYS] = SHARED_SYS
        files[EIO] += (' -Name "diPaint" -SignalType "DI"\n -Name "doSpray" -SignalType "DO"\n'
                       ' -Name "doPaintDone" -SignalType "DO"\n')
        files[MOD2] = PROGRAM.replace(BODY,PAINT).replace('PickMain','PaintMain').replace('tSuction','tSpray')

    def test_roles_and_logical_ports(self):
        self.assertEqual(rapid.read_programs(self.plan, archive(self.files)), SHARED)
        self.files[MOD2] = self.files[MOD2].upper()
        self.files[EIO] = self.files[EIO].lower()
        self.assertEqual(rapid.verify_programs(self.plan, archive(self.files), SHARED), SHARED)

    def test_routines_and_slots_are_task_local(self):
        self.files[MOD2] = self.files[MOD2].replace('0,1,2,3,4,5', '10,1,2,3,4,5')
        self.files[INFO] = self.files[INFO].replace('TASK1:', 'SLOT:').replace('TASK2:', 'TASK1:').replace('SLOT:', 'TASK2:')
        self.files[MOD], self.files[MOD2] = self.files[MOD2], self.files[MOD]
        self.assertEqual(rapid.verify_programs(self.plan, archive(self.files), SHARED), SHARED)
        targets = rapid.read_targets(self.plan, archive(self.files))
        self.assertEqual(targets['pick']['j1'][0], 0.)
        self.assertEqual(targets['spray']['j1'][0], 10.)
        self.assertEqual(targets['pick']['j2'], targets['spray']['j2'])

    def test_distinct_configured_entries(self):
        self.plan['controllers']['spray']['entry'] = 'pickmain'
        for key in ('PIM.xml', MOD2):
            self.files[key] = self.files[key].replace('PaintMain','PickMain')
        with self.assertRaisesRegex(ValueError, '入口重名'):
            rapid.read_programs(self.plan, archive(self.files))

    def test_explicit_mechanical_unit_groups(self):
        # The native 6.08 backup writes the group first. Also accept the previous
        # flag-first spelling, continued lines and different declaration order.
        self.assertEqual(rapid.read_programs(self.plan, archive(self.files)), SHARED)
        rows = SHARED_SYS.splitlines()
        rows[3], rows[4] = rows[4], rows[3]
        self.files[SYS] = '\n'.join(rows).replace('-UseMechanicalUnitGroup "rob1" -MotionTask',
                                                 '-MotionTask\\\r\n -UseMechanicalUnitGroup "ROB1"')
        self.assertEqual(rapid.verify_programs(self.plan, archive(self.files), SHARED), SHARED)

    def test_mechanical_unit_group_conflicts(self):
        first = '-UseMechanicalUnitGroup "rob1"'
        second = '-UseMechanicalUnitGroup "rob2"'
        swapped = SHARED_SYS.replace(first, 'TEMP').replace(second, first).replace('TEMP', second)
        for cfg in [
            SHARED_SYS.replace(first, ''), SHARED_SYS.replace(first, '').replace(second, ''),
            SHARED_SYS.replace(second, '-UseMechanicalUnitGroup "ROB1"'), swapped,
            SHARED_SYS.replace(second, '-UseMechanicalUnitGroup "missing"'),
            SHARED_SYS.replace(first+' -MotionTask', first+' -MotionTask '+first),
            SHARED_SYS.replace('-MotionTask', '-MotionTask -MotionTask', 1),
            SHARED_SYS.replace('-MotionTask', '-MotionTask -Unknown', 1),
            SHARED_SYS.split('MECHANICAL_UNIT_GROUP:')[0],
            SHARED_SYS.replace('-Name "rob2"', '-Name "ROB1"'),
            SHARED_SYS.replace('"ROB_2"', '"ROB_1"'),
            SHARED_SYS.replace('"motion_planner_2"', '"motion_planner_1"'),
        ]:
            with self.subTest(cfg=cfg), self.assertRaisesRegex(ValueError, 'SYS.cfg|MECHANICAL_UNIT_GROUP'):
                rapid.read_programs(self.plan, archive({**self.files, SYS:cfg}))

    def test_cross_task_ports(self):
        for path, signal, other in [
            (MOD2,'diPaint','diPart'), (MOD2,'doPaintDone','doDone'), (MOD2,'doSpray','doVac'),
            (MOD,'diPart','diPaint'), (MOD,'doDone','doPaintDone'), (MOD,'doVac','doSpray'),
        ]:
            changed = {**self.files, path:self.files[path].replace(signal,other)}
            task = 'T_ROB1' if path == MOD else 'T_ROB2'
            with self.subTest(port=other), self.assertRaisesRegex(ValueError, task+'.*'+other):
                rapid.read_programs(self.plan, archive(changed))

    def test_shared_evidence_conflicts(self):
        for path, before, after in [
            ('PIM.xml','<ObjectRef ID="6"/>',''), ('PIM.xml','T_ROB2','T_ROB1'),
            ('PIM.xml','PaintMain','PickMain'), ('PIM.xml','_active Value="true"','_active Value="false"'),
            (SYS,'T_ROB2','T_ROB1'), (SYS,'-MotionTask',''), (SYS,'NORMAL','STATIC'),
            (INFO,'TASK2:', 'TASK1:'), (INFO,'T_ROB2','T_ROB1'), (INFO,'T_ROB2','T_ROB3'),
            (EIO,'"diPaint" -SignalType "DI"','"diPaint" -SignalType "DO"'),
            (EIO,'"doPaintDone"','"doDone"'), (EIO,'"doSpray"','"spare"'),
            (MOD2,'PROC PaintMain()\n','PROC Other()\n'), (MOD2,'jointtarget j1','jointtarget missing'),
        ]:
            with self.subTest(file=path, before=before, after=after):
                self.assertIn(before, self.files[path])
                changed = {**self.files, path:self.files[path].replace(before,after)}
                with self.assertRaises(ValueError):
                    rapid.read_programs(self.plan, archive(changed))
        for path in (MOD, MOD2):
            files = self.files.copy()
            del files[path]
            with self.subTest(missing=path), self.assertRaises(ValueError):
                rapid.read_programs(self.plan, archive(files))

    def test_no_substitution_from_pick_or_plan(self):
        self.files[MOD2] = self.files[MOD2].replace('SetDO doPaintDone,1;', '')
        actual = rapid.read_programs(self.plan, archive(self.files))
        self.assertEqual(actual['spray'], SHARED['spray'][:5]+SHARED['spray'][6:])
        with self.assertRaisesRegex(ValueError, 'PickVC/T_ROB2/PaintMain.*第 6 步.*doDone'):
            rapid.verify_programs(self.plan, archive(self.files), SHARED)

    def test_role_binding_is_fixed(self):
        ctrl = self.plan['controllers']
        for pick, spray in [('T_ROB2','T_ROB1'), ('T_ROB1','T_ROB1'), ('T_ROB2','T_ROB2')]:
            ctrl['pick']['task'], ctrl['spray']['task'] = pick, spray
            with self.subTest(tasks=(pick,spray)), self.assertRaises(ValueError):
                rapid.read_programs(self.plan, archive(self.files))
        with self.assertRaises(ValueError):
            rapid.read_programs({'controllers':{'pick':ctrl['pick']}}, archive(single_files()))


def historical(count, dual):
    pick = []
    for n in range(1, count+1):
        pick.extend([
            ['wait','diPart',1], ['joint','jPickClear',500], ['linear','jPick',150],
            ['set','doVac',1], ['delay',150], ['linear','jPickClear',200],
            ['joint',f'jClear{n}',500], ['linear',f'jPlace{n}',150], ['set','doVac',0],
            ['delay',150], ['linear',f'jClear{n}',200], ['set','doDone',1],
            ['delay',250], ['wait','diPart',0], ['set','doDone',0],
        ])
    programs = {'pick': pick}
    if dual:
        programs['spray'] = [
            ['wait','diPart',1], ['joint','jClear',500], ['joint','jStart',200],
            ['set','doSpray',1], ['linear','jEnd',150], ['set','doSpray',0],
            ['joint','jClear',400], ['set','doDone',1], ['delay',250],
            ['wait','diPart',0], ['set','doDone',0],
        ]*count
    return programs


@unittest.skipUnless(os.getenv('RSQ_TEST_NATIVE'), '需要历史控制器备份')
class NativePrograms(unittest.TestCase):
    def bundle(self, name):
        p = load(ROOT/'examples'/(name+'.json'))
        return p, Path(os.environ['RSQ_TEST_NATIVE'])/name/(p['name']+'.rspag')

    def test_all_three(self):
        for name, count in [('single',1), ('dual',8), ('variant',2)]:
            with self.subTest(name=name):
                p, path = self.bundle(name)
                original = historical(count, name != 'single')
                self.assertEqual(rapid.read_programs(p, path), original)
                targets = rapid.read_targets(p, path)
                self.assertEqual(targets.keys(), original.keys())
                self.assertEqual(targets['pick']['jPickClear'], [.4484,30.1289,-20.2979,0.,80.169,.4484])
                if name == 'dual':
                    for n in (1,2,5,6):
                        self.assertEqual(targets['pick'][f'jClear{n}'], targets['pick'][f'jClear{n+2}'])
                numbered = {}
                for role, actions in original.items():
                    self.assertEqual(targets[role].keys(), {s[1] for s in actions if s[0] in ('joint','linear')})
                    moves = iter(range(1, len(actions)+1))
                    numbered[role] = [[s[0], 'j'+str(next(moves)), s[2]] if s[0] in ('joint','linear') else s
                                      for s in actions]
                self.assertEqual(rapid.verify_programs(p, path, numbered), original)

    def test_legacy_distinct_points(self):
        for name in ('single','dual','variant'):
            p, path = self.bundle(name)
            ir = compile_actions(p)
            expected = {role:ir['tasks'][role] for role in p['controllers']}
            self.assertEqual(rapid.verify_programs(p, path, expected), rapid.read_programs(p, path))
            for role, c in p['controllers'].items():
                if role == 'spray':
                    cycle, src, dest = 'Spray', 'jStart', 'jEnd'
                elif name == 'single':
                    cycle, src, dest = 'Pallet', 'jPickClear', 'jPick'
                else:
                    cycle, src, dest = 'Pallet', 'jClear1', 'jClear2'
                module = f"Backups/{c['name']}/RAPID/TASK1/PROGMOD/{cycle}Cycle.mod"
                with self.subTest(name=name, role=role):
                    changed = copy_target(path, module, src, dest)
                    with self.assertRaisesRegex(ValueError, f'{src}.*{dest}'):
                        rapid.verify_programs(p, changed, expected)

    def test_delete_one_real_vacuum_command(self):
        p, path = self.bundle('dual')
        expected = historical(8, True)
        with ZipFile(path) as z:
            files = {n:z.read(n) for n in z.namelist()}
        module = VC+'RAPID/TASK1/PROGMOD/PalletCycle.mod'
        files[module] = files[module].replace(b'SetDO doVac,1;', b'', 1)
        with self.assertRaisesRegex(ValueError, 'PickVC.*4.*doVac'):
            rapid.verify_programs(p, archive(files), expected)


@unittest.skipUnless(os.getenv('RSQ_TEST_INTEGRATION'), '需要新版控制器备份')
class IntegratedTargets(unittest.TestCase):
    def packages(self):
        for name, folder in [('shared','shared'), ('single','one'), ('variant','two'), ('dual','eight'),
                             ('mixed','mix'), ('relay','relay'), ('cad/cad','w')]:
            p = bind_tasks(load(ROOT/'examples'/(name+'.json')))
            package = Path(os.environ['RSQ_TEST_INTEGRATION'])/folder/(p['name']+'.rspag')
            ir = compile_actions(p)
            yield p, package, {role:ir['tasks'][role] for role in p['controllers']}

    def test_values_match_first_build(self):
        from evidence import check_targets
        for p, package, expected in self.packages():
            with self.subTest(package=package.name):
                self.assertEqual(rapid.verify_programs(p, package, expected), expected)
                targets = rapid.read_targets(p, package)
                self.assertEqual(targets.keys(), expected.keys())
                for role, actions in expected.items():
                    self.assertEqual(targets[role].keys(), {s[1] for s in actions if s[0] in ('joint','linear')})
                    for angles in targets[role].values():
                        self.assertIsInstance(angles, list)
                        self.assertEqual(len(angles), 6)
                        self.assertTrue(all(isinstance(v, float) for v in angles))
                check_targets((package.parent/'first/build.log').read_text(encoding='utf-8-sig').splitlines(), targets)

    def test_collapsed_native_motion(self):
        for p, package, expected in self.packages():
            for role, c in p['controllers'].items():
                cycle, src, dest = ('Spray','j2','j3') if role == 'spray' else ('Pallet','j1','j2')
                module = f"Backups/{c['name']}/RAPID/TASK{c['task'][-1]}/PROGMOD/{cycle}Cycle.mod"
                with self.subTest(package=package.name, role=role):
                    changed = copy_target(package, module, src, dest)
                    label = f"{c['name']}/{c['task']}/{c['entry']}"
                    with self.assertRaisesRegex(ValueError, f'{label}.*{src}.*{dest}'):
                        rapid.verify_programs(p, changed, expected)

    def test_one_axis_change_reaches_log_check(self):
        from evidence import check_targets
        p = bind_tasks(load(ROOT/'examples/shared.json'))
        root = Path(os.environ['RSQ_TEST_INTEGRATION'])/'shared'
        with ZipFile(root/'SharedCell.rspag') as z:
            files = {n:z.read(n) for n in z.namelist()}
        module = 'Backups/SharedVC/RAPID/TASK2/PROGMOD/SprayCycle.mod'
        prefix, marker, data = files[module].partition(b'jointtarget j3 := [[')
        self.assertTrue(marker)
        first, rest = data.split(b',', 1)
        changed = f'{float(first)+.0001:.4f}'
        files[module] = prefix + marker + changed.encode() + b',' + rest
        targets = rapid.read_targets(p, archive(files))
        self.assertEqual(targets['spray']['j3'][0], float(changed))
        with self.assertRaisesRegex(ValueError, '关节目标'):
            check_targets((root/'first/build.log').read_text(encoding='utf-8-sig').splitlines(), targets)
