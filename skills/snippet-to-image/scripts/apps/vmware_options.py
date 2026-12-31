"""VMware machine and hardware selection."""
from dataclasses import dataclass

from ..core.options import option


def _devices():
    # Import the view and its rendering dependencies only when building the CLI.
    from .vmware import DEVICES
    return DEVICES


@dataclass(frozen=True, kw_only=True)
class MachineOptions:
    cli_heading = 'VMware Workstation'

    vm_name: str | None = option('Machine name in the console or summary')
    vm_device: str | None = option('Hardware panel for --view settings', choices_from=_devices)
