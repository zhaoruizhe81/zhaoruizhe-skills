from scripts.apps.surface import CHAT_TARGETS, surface


SURFACES = {
    'deepseek': surface({
        **CHAT_TARGETS, 'think-button': '.think-tool', 'search-button': '.globe-tool', 'send-button': '.submit',
    }),
}
