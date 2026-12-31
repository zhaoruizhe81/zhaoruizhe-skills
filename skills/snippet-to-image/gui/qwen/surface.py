from scripts.apps.surface import CHAT_TARGETS, surface


SURFACES = {
    'qwen': surface({
        **CHAT_TARGETS, 'model': '.model', 'think-button': '.think-tool', 'send-button': '.submit',
    }),
}
