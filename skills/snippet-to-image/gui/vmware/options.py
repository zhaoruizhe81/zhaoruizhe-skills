"""VMware machine and hardware selection."""
from dataclasses import dataclass

from scripts.core.options import option


DEVICES = ('memory', 'cpu', 'disk', 'cdrom', 'network')


@dataclass(frozen=True, kw_only=True)
class MachineOptions:
    __module__ = 'scripts.apps.vmware_options'  # Preserve the public pickle path.
    cli_heading = 'VMware Workstation'
    cli_order = 100

    vm_name: str | None = option('Machine name in the console or summary')
    vm_device: str | None = option('Hardware panel for --view settings', choices=DEVICES)
