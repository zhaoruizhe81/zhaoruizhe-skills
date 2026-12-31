from scripts.apps.surface import surface


SURFACES = {
    'haimian': surface({
        'sidebar': '.sidebar', 'form': '.custom-form', 'lyrics': '.lyrics', 'style': '.style',
        'generate-button': '.generate', 'songs': '.song-list', 'active-song': '.song.active',
        'thread': '.thread', 'composer': '.composer', 'send-button': '.send-button',
    }),
}
