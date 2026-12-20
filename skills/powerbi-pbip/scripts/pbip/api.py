"""原 pbipgen 单文件的兼容导出。"""

from .cli import main
from .model import M_TYPE, TMDL_TYPE, build_index, qid, tag, tmdl_table
from .pbix import (
    _apply_patch_node, _is_visual_path, _qrefs_of, _wrap, _wrap_props, _zip_open,
    inspect_pbix, patch_pbix, patch_titles, title_from_spec,
)
from .project import (
    SCHEMA_PAGE, SCHEMA_PAGES, SCHEMA_PLATFORM, SCHEMA_REPORT, SCHEMA_VERSION, build, w,
)
from .spec import _load_spec
from .validation import IDENT_RE, validate
from .visuals import (
    AGG, AGG_LABEL, AGG_ROLES, ROLES, ROLE_KEY, SCHEMA_VISUAL, VTYPE,
    filters_payload, lit, make_projection, parse_ref, textbox_objects, vco_title_props, visual_json,
)

__all__ = [name for name in globals() if not name.startswith('__')]
