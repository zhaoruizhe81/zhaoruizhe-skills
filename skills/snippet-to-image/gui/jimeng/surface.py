from scripts.apps.surface import STUDIO_TARGETS, surface


SURFACES = {
    'jimeng': surface({**STUDIO_TARGETS, 'topbar': '.topbar', 'content': '.content', 'input': '.input-area'}),
}
