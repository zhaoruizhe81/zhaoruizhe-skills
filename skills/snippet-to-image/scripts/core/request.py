"""Immutable request. Option groups are flat at the CLI/manifest boundary."""
from dataclasses import dataclass
from pathlib import Path

from ..apps.database_options import DatabaseOptions
from ..apps.java_options import JavaOptions
from ..apps.jupyter_options import NotebookOptions
from ..apps.network_options import NetworkOptions
from ..apps.spark_options import ClusterOptions
from ..apps.vmware_options import MachineOptions
from ..apps.wireshark_options import PacketOptions
from ..apps.xshell_options import XshellOptions
from .options import InputOptions, StyleOptions, TerminalOptions, WindowOptions


# Direct bases define CLI section order. Dataclasses collect fields in reverse MRO.
@dataclass(frozen=True, kw_only=True)
class Request(InputOptions, StyleOptions, WindowOptions, TerminalOptions, XshellOptions,
              DatabaseOptions, JavaOptions, NotebookOptions, PacketOptions, MachineOptions, NetworkOptions, ClusterOptions):
    index: int | None = None
    base: Path = Path('.')
    origins: tuple[tuple[str, str], ...] = ()

    @classmethod
    def from_values(cls, values, *, origins=None, index=None, base=Path('.')):
        options = {key: tuple(value) if isinstance(value, list) else value for key, value in values.items()}
        sources = origins if origins is not None else dict.fromkeys(values, 'cli')
        return cls(index=index, base=base, origins=tuple(sorted(sources.items())), **options)

    def origin(self, name):
        return dict(self.origins).get(name)

    def supplied(self):
        return {key: getattr(self, key) for key, _ in self.origins}
