from scripts.apps.surface import surface


SURFACES = {
    'coze': surface({
        'sidebar': '.cz-sidebar', 'main': '.cz-main', 'thread': '.cz-thread',
        'composer': '.cz-composer', 'send-button': '.cz-submit',
        'persona': '.cz-persona', 'settings': '.cz-settings', 'preview': '.cz-preview',
        'canvas': '.wf-canvas', 'selected-node': '.wf-node.wf-selected', 'trial': '.wf-trial',
        'toolbar': '.wf-tools', 'run-button': '.wf-tools .wf-run',
    }),
}
