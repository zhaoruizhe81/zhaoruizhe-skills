from scripts.apps.surface import CHAT_TARGETS, surface


SURFACES = {
    'xinghuo': surface({
        **CHAT_TARGETS, 'send-button': '.send', 'agent': '.agent-info', 'library': '.library',
        'library-tools': '.library-tools', 'upload-button': '.library-tools .upload',
    }),
}
