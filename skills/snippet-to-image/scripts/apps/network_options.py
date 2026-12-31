"""Windows and network workspace selection."""
from dataclasses import dataclass

from scripts.core.options import option


@dataclass(frozen=True, kw_only=True)
class NetworkOptions:
    cli_heading = 'Windows Server and network nodes'

    node: str | None = option('Database object, Windows selection, network node or Hadoop host/IP')
    panel: str | None = option('Access, SSMS or Windows subpage, such as design or security')
    icon_color: str | None = option('eNSP topology icon set', choices=('blue', 'orange'))
    show_ports: bool = option('Show port labels on eNSP or Packet Tracer links', default=False)
