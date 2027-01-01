"""Option scope is defined by declarations, never by a scan of enabled views."""
from ..plugins.options import SHARED_VIEW_OPTIONS, option_names


# Window controls, like provider settings, require an explicit ViewSpec claim.
WINDOW_CONTROLS = frozenset(('width', 'tabs', 'active_tab', 'rows', 'box'))
GENERAL = option_names(()) - SHARED_VIEW_OPTIONS - WINDOW_CONTROLS

# Width and terminal height are reusable display settings. Named tabs, highlights
# and object selections belong to the software that interpreted them.
PORTABLE = (GENERAL | {'width', 'rows'}) - {'select_cell'}
