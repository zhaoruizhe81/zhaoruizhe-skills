"""Wireshark packet and field selection."""
from dataclasses import dataclass

from ..core.options import option


@dataclass(frozen=True, kw_only=True)
class PacketOptions:
    cli_heading = 'Wireshark'

    packet_number: int | None = option('Original number in the packet list', type=int)
    packet_field: str | None = option('Select a named field and its byte range')
