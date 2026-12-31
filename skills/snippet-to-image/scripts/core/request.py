"""Immutable request. Option groups are flat at the CLI/manifest boundary."""
from dataclasses import dataclass
from pathlib import Path

from gui.jupyter.options import NotebookOptions
from gui.keil.options import KeilOptions
from gui.pycharm.options import PythonOptions
from gui.spark.options import ClusterOptions
from gui.vmware.options import MachineOptions
from gui.wireshark.options import PacketOptions
from gui.xshell.options import XshellOptions
from scripts.apps.database_options import DatabaseOptions
from scripts.apps.java_options import JavaOptions
from scripts.apps.network_options import NetworkOptions
from scripts.core.options import InputOptions, StyleOptions, TerminalOptions, WindowOptions


# Direct bases define CLI section order. Dataclasses collect fields in reverse MRO.
@dataclass(frozen=True, kw_only=True)
class Request(InputOptions, StyleOptions, WindowOptions, TerminalOptions, XshellOptions,
              DatabaseOptions, JavaOptions, NotebookOptions, PacketOptions, MachineOptions, NetworkOptions, ClusterOptions,
              PythonOptions, KeilOptions):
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
