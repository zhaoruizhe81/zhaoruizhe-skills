from dataclasses import dataclass

from scripts.core.options import option


@dataclass(frozen=True, kw_only=True)
class JianyingOptions:
    cli_heading = '剪映专业版'
    cli_order = 150

    playhead: float | None = option('Timeline position in seconds, starting at zero', type=float, bounds=(0, 86400))
