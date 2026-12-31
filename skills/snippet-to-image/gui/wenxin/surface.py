from scripts.apps.surface import CHAT_TARGETS, surface


SURFACES = {
    'wenxin': surface({
        **CHAT_TARGETS, 'send-button': '.send', 'agent': '.intro', 'studio': '.thread.studio',
        'first-record': '.studio > .record:first-child', 'first-gallery': '.studio > .record:first-child .gallery',
    }),
}
