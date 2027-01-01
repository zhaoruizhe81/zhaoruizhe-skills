from dataclasses import dataclass

from scripts.core.options import option


@dataclass(frozen=True, kw_only=True)
class PythonOptions:
    cli_heading = 'PyCharm'
    cli_order = 130

    interpreter: str | None = option('Displayed Python interpreter name or path')
