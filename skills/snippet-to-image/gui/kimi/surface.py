from scripts.apps.surface import CHAT_TARGETS, surface


SURFACES = {
    'kimi': surface({**CHAT_TARGETS, 'model': '.model', 'send-button': '.submit'}),
}
