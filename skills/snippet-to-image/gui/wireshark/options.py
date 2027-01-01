"""Wireshark packet and field selection."""
from dataclasses import dataclass

from scripts.core.options import option


@dataclass(frozen=True, kw_only=True)
class PacketOptions:
    __module__ = 'scripts.apps.wireshark_options'  # Preserve the public pickle path.
    cli_heading = 'Wireshark'
    cli_order = 90

    packet_number: int | None = option('Original number in the packet list', type=int)
    packet_field: str | None = option('Select a named field and its byte range')
