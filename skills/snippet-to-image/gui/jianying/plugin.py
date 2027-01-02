"""Offline Jianying Professional stills. No media player or exporter is launched."""
from scripts.apps.registry import Template, ViewSpec, WORKBENCH
from scripts.content.scene import IMAGE_MIMES


ASSETS = ('preview', 'media.image', 'tracks.clips.image', 'captions.image', 'drafts.image')


def is_image(path):
    return bool(path and path.suffix.lower() in IMAGE_MIMES)


def configuration(plan, clock=None):
    from .content import load_scene

    return dict(view=plan.spec.view, frame=plan.frame, width=plan.width,
                **load_scene(plan, image=is_image(plan.request.input)))


def validate(req, view):
    if req.input and req.input.suffix.lower() in ('.mov', '.mp4', '.mkv', '.avi', '.webm', '.mp3', '.wav', '.m4a'):
        raise ValueError('剪映只绘制静态截图，请提供 PNG/JPEG、字幕、场景 JSON 或明文 draft_content.json')
    if req.input and req.decode_escapes and (is_image(req.input) or req.input.suffix.lower() == '.json'):
        raise ValueError('--decode-escapes 只适用于剪映文本或字幕')


def register(registry):
    template = Template('剪映专业版', 'jianying', 'renderJianying', configuration, lambda req: (1440, 14), min_width=960)
    common = ('width', 'project', 'playhead', 'node')
    for view, options in (('editor', (*common, 'panel')), ('home', ('width', 'project')),
                          ('captions', common), ('timeline', common), ('export', common)):
        registry.add(ViewSpec('jianying', view, template, WORKBENCH, options, allow_empty=True,
                              binary=is_image, validate=validate, assets=ASSETS, trim_assets=ASSETS))
    registry.application('jianying', aliases=('jy',), default='editor')
