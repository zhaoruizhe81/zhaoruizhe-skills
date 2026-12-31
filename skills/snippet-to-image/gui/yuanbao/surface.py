from scripts.apps.surface import CHAT_TARGETS, surface


SURFACES = {
    'yuanbao': surface({
        **CHAT_TARGETS, 'model': '.model', 'search-button': '.search-tool', 'send-button': '.submit',
    }),
}
