"""Proteus 8.17 Cortex-M circuit profiles. RCC selects the CPU clock in firmware."""
from dataclasses import replace

from .profiles import POWER, arm_device, device_profile, profile_for, system_for


def is_arm(manifest):
    return arm_device(manifest.get('mcu', {}).get('device'))


def oscillator(mcu, profile=None):
    board = (profile or device_profile(mcu['device']) or {}).get('onboard')
    if not board and mcu.get('clockSource') != 'HSE':
        return '0'
    hz = board['oscillatorsHz']['HSE'] if board else mcu['clockHz']
    return f'{hz//1000000}MHz' if hz % 1000000 == 0 else f'{hz}Hz'


def supply_pins(profile):
    return system_for(profile)['supply']


def decoupling(profile):
    return tuple(system_for(profile)['decoupling'])


def regulator_caps(profile):
    return system_for(profile)['regulatorCaps']


def power_script(vcc_rail=POWER['defaultRail']):
    # In ISIS the hidden pin must bind to the actual labelled terminal rail.
    bindings = {**POWER['bindings'], 'VCC': POWER['vccTargets'][vcc_rail]}
    rows = ['{*RAILS}', *(f'{{{k}={v}}}' for k, v in POWER['rails'].items()),
            '{*BINDINGS}', *(f'{{{k}={v}}}' for k, v in bindings.items())]
    return ('\n'.join(rows) + '\n').encode('ascii')


def add_system(sch, mcu, program, *, offset=(0, 0), prefix=''):
    profile = profile_for({'mcu': mcu})
    system = system_for(profile)
    ref = mcu['ref']
    props = {'PROGRAM': program, 'OSC': oscillator(mcu, profile)}
    if sch.vcc_rail == POWER['sharedRail']:
        props.update(POWER['sharedProperties'])
    if system['clockScale'] is not None:
        props['CLOCK_SCALE'] = system['clockScale']
    if profile['package']:
        props['PACKAGE'] = profile['package']
    sch.add(ref, mcu['device'], at=offset, properties=props)

    def rail(name, ep):
        sch.connect(sch._terminal(name), ep)

    if 'bbox' in system:
        inst = sch.components[ref]
        inst.footprint = replace(inst.footprint, bbox=tuple(system['bbox']))
    for pin, supply in system['supply'].items():
        if pin not in system['hiddenPowerPins']:
            rail(supply, f'{ref}.{pin}')
    if 'onboard' in profile:
        return
    layout = system['layout']

    def position(xy):
        return offset[0] + xy[0], offset[1] + xy[1]

    def passive(label, device, value, xy=None):
        sch.add(prefix + label, device, at=position(xy or layout[label]), properties={'VALUE': value})
        return prefix + label

    bias = f"{system['biasKOhm']}k"
    for label, pin in zip(('SYSB', 'SYSB1'), system['bootLabels'], strict=True):
        res = passive(label, 'RES', bias)
        left = layout[label][0] < 0
        sch.connect(f'{ref}.{pin}', res + ('.2' if left else '.1'))
        rail('GND', res + ('.1' if left else '.2'))
    reset_r = passive('SYSR', 'RES', bias)
    reset_c = passive('SYSC', 'CAP', f"{system['resetCapNF']}nF")
    sch.connect(f"{ref}.{system['resetPin']}", reset_r + '.1', reset_c + '.1')
    rail(POWER['sharedRail'], reset_r + '.2')
    rail('GND', reset_c + '.2')
    for i, (pin, value) in enumerate(system['regulatorCaps'].items(), 1):
        name = passive(f'SYSV{i}', 'CAP', value)
        sch.connect(f'{ref}.{pin}', name+'.1')
        rail('GND', name+'.2')
    x, y, step = layout['decoupling']
    for i, value in enumerate(system['decoupling'], 1):
        label = passive(f'SYSC{i}', 'CAP', value, (x + (i - 1) * step, y))
        rail(POWER['sharedRail'], label + '.1')
        rail('GND', label + '.2')
    if mcu.get('clockSource') == 'HSE':
        sch.add(prefix + 'SYSY', 'CRYSTAL', at=position(layout['SYSY']), rotation=90,
                 properties={'FREQ': props['OSC'], 'VALUE': props['OSC']})
        for i, name in enumerate(system['hseLabels'], 1):
            cap = passive(f'SYSCX{i}', 'CAP', f"{system['hseCapPF']}pF")
            sch.connect(f'{ref}.{name}', f'{prefix}SYSY.{i}', cap + '.1')
            rail('GND', cap + '.2')
