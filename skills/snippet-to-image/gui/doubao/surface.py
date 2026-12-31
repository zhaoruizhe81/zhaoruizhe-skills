from scripts.apps.surface import CHAT_TARGETS, surface


SURFACES = {
    'doubao': surface({**CHAT_TARGETS, 'model': '.model', 'send-button': '.submit'}),
}
