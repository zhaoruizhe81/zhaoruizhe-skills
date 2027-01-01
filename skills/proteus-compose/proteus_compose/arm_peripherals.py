"""Board-side APB2 address and clock routing for ARM peripheral adapters."""
from .arm_bus import Bus
from .arm_sensors import Sensors
from .engine import require


class ArmPeripherals:
    def __init__(self, plan, gpio, trace):
        self.f401 = plan.f401
        options = {'f401': True, 'gpio': gpio} if self.f401 else {}
        self.regions = {}
        self.devices = []
        for config, adapter, clock_bit, extra in (
            (plan.bus, Bus, 4, {'trace': trace}),
            (plan.sensors, Sensors, 8, {}),
        ):
            device = adapter(config, **options, **extra) if config else None
            if device is not None:
                self.devices.append(device)
            self.regions[adapter.bases[self.f401]] = (clock_bit, device)

    def __iter__(self):
        return iter(self.devices)

    def route(self, address, registers):
        region = self.regions.get(address & ~0x3ff)
        if region is None:
            return None
        clock_bit, device = region
        if self.f401:
            require(registers.get(0x40023844, 0) & (1 << clock_bit),
                    f'访问未启用 APB2 时钟的外设 {address:#x}')
        require(device is not None, f'未配置 ADC1/USART1 {address:#x}')
        return device
