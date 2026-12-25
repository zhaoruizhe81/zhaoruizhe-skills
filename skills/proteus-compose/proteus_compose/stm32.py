"""Proteus 8.17 Cortex-M circuit profiles. RCC selects the CPU clock in firmware."""
from __future__ import annotations
from dataclasses import replace


def arm_device(device):
    from .profiles import is_f401
    return device in ('STM32F103C8', 'BLUEPILL') or is_f401(device or '')


def is_arm(manifest):
    return arm_device(manifest.get('mcu', {}).get('device'))


def oscillator(mcu):
    if mcu['device'] == 'BLUEPILL':
        return '8MHz'
    if mcu.get('clockSource') != 'HSE':
        return '0'
    hz = mcu['clockHz']
    return f'{hz//1000000}MHz' if hz % 1000000 == 0 else f'{hz}Hz'


def supply_pins(profile):
    pins = {'VDD': '3V3', 'VSS': 'GND'}
    if 'onboard' in profile:
        return profile['onboard']['supply']
    if profile['architecture'] == 'cortex-m4':
        pins.update({'VBAT':'3V3', 'VREF+': '3V3', 'VSSA/VREF-': 'GND'})
        if 'VDDA' in profile['systemPins']:
            pins['VDDA'] = '3V3'
    else:
        pins.update(VDDA='3V3', VBAT='3V3', VSSA='GND')
    return pins


def decoupling(profile):
    if profile['architecture'] == 'cortex-m4':
        # One bypass per digital supply plus the analog pair and bulk capacitor.
        count = len(str(profile['systemPins']['VDD']).split('/'))
        return ('100nF',) * (count + 1) + ('1uF', '4.7uF')
    return ('100nF',) * 4 + ('4.7uF',)


def regulator_caps(profile):
    if 'VCAP_2' in profile['systemPins']:
        return {'VCAP_1': '2.2uF', 'VCAP_2': '2.2uF'}
    return {'VCAP_1': '4.7uF'} if 'VCAP_1' in profile['systemPins'] else {}


def power_script(vcc_rail='5V'):
    # In ISIS the hidden pin must bind to the actual labelled terminal rail.
    target = {'5V': b'+5V', '3V3': b'VCC/VDD'}[vcc_rail]
    return (b'{*RAILS}\n{GND=0,POWER}\n{VCC/VDD=3.3,POWER}\n'
            b'{+5V=5,POWER}\n{*BINDINGS}\n{VDD=VCC/VDD}\n{VCC=' + target + b'}\n{VSS=GND}\n')


def add_system(sch, mcu, program):
    from .profiles import profile_for
    profile = profile_for({'mcu': mcu})
    ref = mcu['ref']
    board = mcu['device'] == 'BLUEPILL'
    f401 = profile['architecture'] == 'cortex-m4'
    hse = mcu.get('clockSource', 'HSI') == 'HSE'
    props = {'PROGRAM': program, 'OSC': oscillator(mcu)}
    if sch.vcc_rail == '3V3':
        # ISIS also creates a terminal for the hidden supply pin by default.
        props['VDD'] = 'VCC'
    if not f401:
        props['CLOCK_SCALE'] = 'Off'
    if not board:
        props['PACKAGE'] = profile['package']
    sch.add(ref, mcu['device'], at=(0, 0), properties=props)
    if board:
        # The board's decorative right-hand BOX is not the symbol body.
        inst = sch.components[ref]
        inst.footprint = replace(inst.footprint, bbox=(2, -19, 12, 1))
        sch.connect(sch._terminal('3V3'), f'{ref}.VBAT')
        return

    def rail(name, ep):
        sch.connect(sch._terminal(name), ep)

    def passive(label, device, value, xy):
        sch.add(label, device, at=xy, properties={'VALUE': value})

    for pin, supply in supply_pins(profile).items():
        if pin not in ('VSS', 'VDD'):
            rail(supply, f'{ref}.{pin}')
    for res, pin, xy in [('SYSB', 'BOOT0', (28, -47) if f401 else (24, -33)), ('SYSB1', 'PB2', (-12, -20))]:
        passive(res, 'RES', '10k', xy)
        left = pin == 'PB2'
        sch.connect(f'{ref}.{pin}', res + ('.2' if left else '.1'))
        rail('GND', res + ('.1' if left else '.2'))
    passive('SYSR', 'RES', '10k', (30, -40) if f401 else (24, 2))
    passive('SYSC', 'CAP', '100nF', (41, -40) if f401 else (24, -4))
    sch.connect(f'{ref}.NRST', 'SYSR.1', 'SYSC.1')
    rail('3V3', 'SYSR.2')
    rail('GND', 'SYSC.2')
    for i, (pin, value) in enumerate(regulator_caps(profile).items(), 1):
        name = f'SYSV{i}'
        passive(name, 'CAP', value, (13 + 11*i, -56))
        sch.connect(f'{ref}.{pin}', name+'.1')
        rail('GND', name+'.2')
    for i, value in enumerate(decoupling(profile), 1):
        label = f'SYSC{i}'
        xy = (-30 + (i-1)*9, 11) if f401 else (-17 + (i - 1) * 12, 12)
        passive(label, 'CAP', value, xy)
        rail('3V3', label + '.1')
        rail('GND', label + '.2')
    if hse:
        sch.add('SYSY', 'CRYSTAL', at=(28, -27) if f401 else (26, -22), rotation=90,
                 properties={'FREQ': props['OSC'], 'VALUE': props['OSC']})
        clock_pins = ('PH0/OSC_IN', 'PH1/OSC_OUT') if f401 else ('OSCIN_PD0', 'OSCOUT_PD1')
        for i, name in enumerate(clock_pins, 1):
            cap = f'SYSCX{i}'
            xy = (41, -21 if i == 1 else -33) if f401 else (34, -16 if i == 1 else -28)
            passive(cap, 'CAP', '18pF', xy)
            sch.connect(f'{ref}.{name}', f'SYSY.{i}', cap + '.1')
            rail('GND', cap + '.2')
