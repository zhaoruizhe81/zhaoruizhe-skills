"""Xshell split terminal options."""
from dataclasses import dataclass
from pathlib import Path

from scripts.core.options import names, option, selectors


@dataclass(frozen=True, kw_only=True)
class XshellOptions:
    __module__ = 'scripts.apps.xshell_options'  # Preserve the public pickle path.
    cli_heading = 'Xshell and Windows Terminal'
    cli_order = 50
    cli_shared = dict.fromkeys(('cmd', 'powershell'), ('right_input', 'right_text', 'focus', 'split', 'right_box'))

    right_input: Path | None = option('Second log file', type=Path, exclusive='right',
                                      clear_explicitly='requires preset xshell or a Windows Terminal split')
    right_text: str | None = option('Second pane inline text', exclusive='right',
                                    clear_explicitly='requires preset xshell or a Windows Terminal split')
    clock: bool = option('Simulate date using the local render time', default=False, exclusive='right')
    right_tabs: str | None = option('Session names for the right pane', parse=names)
    right_active_tab: int | None = option('Selected right tab, starting at 1', type=int, tab_names='right_tabs')
    focus: str | None = option(choices=('left', 'right'))
    split: int | None = option('Left pane percentage, 20-80 (Xshell 72, Windows Terminal 50)', type=int, bounds=(20, 80))
    right_box: tuple[str, ...] = option('Mark in the right pane, same format as --box', default=(), parse=selectors)
