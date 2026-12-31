from scripts.apps.surface import STUDIO_TARGETS, surface


SURFACES = {
    'kling': surface({
        **STUDIO_TARGETS, 'editor': '.editor', 'keyframes': '.keyframes', 'history': '.history',
        'records': '.records', 'toolbar': '.toolbar',
    }),
}
