from scripts.apps.surface import JAVA_TARGETS, surface


SURFACES = {
    'idea': surface({
        **JAVA_TARGETS, 'project': '.project', 'tabs': '.editor-tabs', 'toolbar': '.toolbar',
    }, locales=('en-US',)),
}
