from dataclasses import dataclass

from scripts.core.options import option, strings


@dataclass(frozen=True, kw_only=True)
class KeilOptions:
    cli_heading = 'Keil uVision'
    cli_order = 140

    register: tuple[str, ...] = option('Register snapshot (repeatable)', default=(), metavar='NAME=VALUE', parse=strings)
    memory: tuple[str, ...] = option('Hex address and bytes (repeatable)', default=(), metavar='ADDR: BYTES', parse=strings)
