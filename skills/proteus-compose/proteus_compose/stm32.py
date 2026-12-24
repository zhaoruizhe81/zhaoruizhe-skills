"""Proteus 8.17 Cortex-M3 circuit profiles. The CPU clock is chosen by RCC in firmware."""
from __future__ import annotations
from dataclasses import replace


def is_arm(manifest):
    return manifest.get('mcu', {}).get('device') in ('STM32F103C8', 'BLUEPILL')


def power_script():
    # In ISIS the hidden pin must bind to the actual labelled terminal rail.
    return (b'{*RAILS}\n{GND=0,POWER}\n{VCC/VDD=3.3,POWER}\n'
            b'{+5V=5,POWER}\n{*BINDINGS}\n{VDD=VCC/VDD}\n{VCC=+5V}\n{VSS=GND}\n')


def add_system(sch, mcu, program):
    ref = mcu['ref']
    board = mcu['device'] == 'BLUEPILL'
    hse = mcu.get('clockSource', 'HSI') == 'HSE'
    props = {'PROGRAM': program, 'OSC': '8MHz' if board or hse else '0', 'CLOCK_SCALE': 'Off'}
    if not board:
        props['PACKAGE'] = 'QFP50P900X900X160-48'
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

    for name in ('VDDA', 'VBAT'):
        rail('3V3', f'{ref}.{name}')
    rail('GND', f'{ref}.VSSA')
    for res, pin, xy in [('SYSB', 'BOOT0', (24, -33)), ('SYSB1', 'PB2', (-12, -20))]:
        passive(res, 'RES', '10k', xy)
        left = pin == 'PB2'
        sch.connect(f'{ref}.{pin}', res + ('.2' if left else '.1'))
        rail('GND', res + ('.1' if left else '.2'))
    passive('SYSR', 'RES', '10k', (24, 2))
    passive('SYSC', 'CAP', '100nF', (24, -4))
    sch.connect(f'{ref}.NRST', 'SYSR.1', 'SYSC.1')
    rail('3V3', 'SYSR.2')
    rail('GND', 'SYSC.2')
    # Three digital supply pairs, VDDA and a bulk capacitor share the declared 3.3 V rail.
    for i, value in enumerate(('100nF', '100nF', '100nF', '100nF', '4.7uF'), 1):
        label = f'SYSC{i}'
        passive(label, 'CAP', value, (-17 + (i - 1) * 12, 12))
        rail('3V3', label + '.1')
        rail('GND', label + '.2')
    if hse:
        sch.add('SYSY', 'CRYSTAL', at=(26, -22), rotation=90,
                properties={'FREQ': '8MHz', 'VALUE': '8MHz'})
        for i, name in enumerate(('OSCIN_PD0', 'OSCOUT_PD1'), 1):
            cap = f'SYSCX{i}'
            passive(cap, 'CAP', '18pF', (34, -16 if i == 1 else -28))
            sch.connect(f'{ref}.{name}', f'SYSY.{i}', cap + '.1')
            rail('GND', cap + '.2')
