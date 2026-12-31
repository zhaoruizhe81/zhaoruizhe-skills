"""Validate each F401 board and connect its generated MDK target to App/."""

import re
import xml.etree.ElementTree as ET


NODES = {'Master': 1, 'Slave': 2}
APP = ('start.s', 'node.c', 'node.h', 'control.h', 'oled.c', 'link.sct')
CPU = 'IRAM(0x20000000-0x2000FFFF) IROM(0x8000000-0x803FFFF) CLOCK(16000000) CPUTYPE("Cortex-M4")'


def check(ok, message):
    if not ok:
        raise ValueError(message)


def paths(root, name):
    folder = root / name
    return folder / f'{name}.ioc', folder / 'MDK-ARM' / f'{name}.uvprojx'


def check_ioc(path, name):
    cfg = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line or line.startswith('#'):
            continue
        key, sep, value = line.partition('=')
        check(sep and key not in cfg, f'{name} .ioc key {key}')
        cfg[key] = value

    def expect(key, value):
        check(cfg.get(key) == value, f'{name} {key}: expected {value!r}, got {cfg.get(key)!r}')

    expect('Mcu.CPN', 'STM32F401CCUx')
    expect('Mcu.Package', 'UFQFPN48')
    expect('ProjectManager.ProjectName', name)
    expect('ProjectManager.ProjectFileName', f'{name}.ioc')
    expect('ProjectManager.TargetToolchain', 'MDK-ARM V5.32')
    expect('ProjectManager.FirmwarePackage', 'STM32Cube FW_F4 V1.28.3')
    for field in ('UAScriptAfterPath', 'UAScriptBeforePath', 'ToolChainLocation', 'CustomerFirmwarePackage'):
        expect('ProjectManager.' + field, '')
    for field in ('HSI_VALUE', 'SYSCLKFreq_VALUE', 'CortexFreq_Value', 'AHBFreq_Value', 'APB1Freq_Value', 'APB2Freq_Value'):
        expect('RCC.' + field, '16000000')
    check(cfg.get('RCC.SYSCLKSource', 'RCC_SYSCLKSOURCE_HSI') == 'RCC_SYSCLKSOURCE_HSI', f'{name} HSI')
    expect('TIM3.Prescaler', '15')
    expect('TIM3.Period', '999')
    expect('SH.S_TIM3_CH1.0', 'TIM3_CH1,PWM Generation1 CH1')
    expect('USART1.BaudRate', '115200')
    expect('USART2.BaudRate', '9600')

    signals = {'PA2': 'USART2_TX', 'PA3': 'USART2_RX', 'PA6': 'S_TIM3_CH1',
               'PA8': 'GPXTI8', 'PA9': 'GPXTI9', 'PB6': 'USART1_TX', 'PB7': 'USART1_RX',
               'VP_SYS_VS_Systick': 'SYS_VS_Systick'}
    labels = {'PA8': 'ENC_A', 'PA9': 'ENC_B'}
    for pin in labels:
        expect(pin + '.GPIO_ModeDefaultEXTI', 'GPIO_MODE_IT_RISING_FALLING')
    up = {'PB3': 'HOME', 'PB4': 'LIMIT', 'PB5': 'GRIP_CLOSED', 'PB8': 'GRIP_OPEN'}
    down = {'PA4': 'TEST_MUTE', 'PA5': 'TEST_CRC', 'PA7': 'TEST_LOAD', 'PB12': 'TEST_BRAKE', 'PB15': 'TRIP_IN'}
    for pin, label in (up | down).items():
        labels[pin] = label
        signals[pin] = 'GPIO_Input'
        expect(pin + '.GPIO_PuPd', 'GPIO_PULLUP' if pin in up else 'GPIO_PULLDOWN')
    outputs = {'PA0-WKUP': 'CONTROL_TICK', 'PA15': 'TRIP_OUT', 'PB0': 'DIR_POS',
               'PB1': 'DIR_NEG', 'PB9': 'GRIP_REQ', 'PB10': 'ALARM'}
    if name == 'Master':
        outputs.update(PB13='OLED_SCL', PB14='OLED_SDA')
    for pin, label in outputs.items():
        labels[pin] = label
        signals[pin] = 'GPIO_Output'
        oled = label.startswith('OLED_')
        expect(pin + '.PinState', 'GPIO_PIN_SET' if oled else 'GPIO_PIN_RESET')
        if oled:
            expect(pin + '.GPIO_ModeDefaultOutputPP', 'GPIO_MODE_OUTPUT_OD')
    for pin, label in labels.items():
        expect(pin + '.GPIO_Label', label)
    for pin, signal in signals.items():
        expect(pin + '.Signal', signal)
    expect('Mcu.PinsNb', str(len(signals)))
    indexed = {k: v for k, v in cfg.items() if re.fullmatch(r'Mcu\.Pin\d+', k)}
    check(set(indexed) == {f'Mcu.Pin{i}' for i in range(len(signals))} and set(indexed.values()) == set(signals)
          and {k[:-7] for k in cfg if k.endswith('.Signal')} == set(signals), f'{name} pin inventory')
    return {'pins': signals | labels, 'clockHz': 16000000, 'pwmHz': 1000,
            'baud': [115200, 9600], 'package': cfg['ProjectManager.FirmwarePackage']}


def files(name):
    return {f: {'.c': '1', '.s': '2', '.h': '5'}[f[-2:]] for f in APP
            if f != 'link.sct' and (f != 'oled.c' or name == 'Master')}


def check_app(app):
    # The HAL scaffold is never linked. Cross-check the fixed register setup in the demo itself.
    def compact(filename):
        text = (app / filename).read_text(encoding='utf-8-sig')
        return re.sub(r'/\*.*?\*/|//[^\n]*|\s+', '', text, flags=re.S)

    node = compact('node.c')
    for statement in ('A(32)=0x02007700;', 'B(32)=0x77000000;', 'A(0)=BIT(30)|BIT(13)|BIT(7)|BIT(5)|1;',
                      'B(4)=BIT(13)|BIT(14);', 'B(0)=BIT(28)|BIT(26)|BIT(20)|BIT(18)|BIT(15)|BIT(13)|BIT(2)|1;',
                      'B(0)=BIT(20)|BIT(18)|BIT(15)|BIT(13)|BIT(2)|1;', 'T(40)=15;', 'T(44)=999;',
                      'LINK(8)=139;', 'HOST(8)=1667;', 'REG(0xe000e014)=15999;'):
        check(statement in node, f'node.c register setup differs: {statement}')
    oled = compact('oled.c')
    check('#defineSCL(1u<<13)' in oled and '#defineSDA(1u<<14)' in oled, 'oled.c PB13/PB14')
    check('start.o(RESET,+First)' in compact('link.sct'), 'link.sct reset vector')
    check('DCD0x20010000,Reset_Handler,' in compact('start.s'), 'start.s SP/reset')


def options(name):
    return {'TargetCommonOption/Cpu': CPU,
            'TargetArmAds/Cads/Optim': '3',
            'TargetArmAds/Cads/VariousControls/Define': f'STM32F401xC,NODE={NODES[name]}',
            'TargetArmAds/Cads/VariousControls/IncludePath': '../../App',
            'TargetArmAds/LDads/umfTarg': '0', 'TargetArmAds/LDads/useFile': '1',
            'TargetArmAds/LDads/ScatterFile': r'..\..\App\link.sct',
            'TargetArmAds/LDads/Misc': '--entry=Reset_Handler'}


def target_of(doc, name):
    targets = doc.findall('Targets/Target')
    check(len(targets) == 1 and targets[0].findtext('TargetName') == name, f'{name} TargetName')
    target = targets[0]
    check(target.findtext('TargetOption/TargetCommonOption/Device') == 'STM32F401CCUx', f'{name} Device')
    return target


def wire(path, name):
    doc = ET.parse(path)
    target = target_of(doc, name)
    for key, value in options(name).items():
        field = target.find('TargetOption/' + key)
        check(field is not None, f'{name} missing {key}')
        field.text = value
    for key in ('RunUserProg1', 'RunUserProg2'):
        for field in target.iter(key):
            field.text = '0'
    groups = target.find('Groups')
    check(groups is not None, f'{name} missing Groups')
    groups.clear()
    group = ET.SubElement(groups, 'Group')
    ET.SubElement(group, 'GroupName').text = 'Dual axis register firmware'
    entries = ET.SubElement(group, 'Files')
    for filename, kind in files(name).items():
        item = ET.SubElement(entries, 'File')
        ET.SubElement(item, 'FileName').text = filename
        ET.SubElement(item, 'FileType').text = kind
        ET.SubElement(item, 'FilePath').text = rf'..\..\App\{filename}'
    ET.indent(doc, space='  ')
    doc.write(path, encoding='UTF-8', xml_declaration=True)


def check_project(path, name):
    doc = ET.parse(path)
    target = target_of(doc, name)
    check(target.findtext('ToolsetName') == 'ARM-ADS' and target.findtext('uAC6', '0') == '0', f'{name} ARMCC5')
    expected = options(name) | {'TargetCommonOption/OutputDirectory': name + '\\',
                                'TargetCommonOption/OutputName': name,
                                'TargetCommonOption/CreateExecutable': '1',
                                'TargetCommonOption/CreateHexFile': '1',
                                'CommonProperty/IncludeInBuild': '1', 'TargetArmAds/Cads/uC99': '1'}
    for key, value in expected.items():
        check(target.findtext('TargetOption/' + key) == value, f'{name} {key} expected {value}')
    for field in doc.iter():
        if field.tag in {'RunUserProg1', 'RunUserProg2', 'IncludeInBuild'}:
            check(field.text == ('1' if field.tag == 'IncludeInBuild' else '0'), f'{name} {field.tag}')
        if field.tag in {'MiscControls', 'Undefine', 'UserProg1Name', 'UserProg2Name', 'CustomArgument',
                         'LinkerInputFile', 'IncludeLibs', 'IncludeLibsPath', 'FileOption', 'GroupOption'}:
            check(not len(field) and not (field.text or '').strip(), f'{name} unexpected {field.tag}')
    actual = [(f.findtext('FileName'), f.findtext('FileType'), f.findtext('FilePath')) for f in doc.iter('File')]
    check(actual == [(f, kind, rf'..\..\App\{f}') for f, kind in files(name).items()], f'{name} file list {actual}')
