from scripts.apps.surface import surface
from scripts.apps.windows_terminal import TARGETS


SURFACES = {'cmd': surface(TARGETS, locales=('zh-CN', 'en-US'))}
