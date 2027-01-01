"""Orchestrate lazy rendering and close resources even if a later page fails."""
from contextlib import ExitStack, closing
from datetime import datetime
from functools import partial

from ..engines.document import layout_pages
from ..engines.browser import Browser, RenderPage
from ..plugins.lifecycle import generation
from .output import Output, Page
from .plan import make_plans


def _now():
    return datetime.now().astimezone()


class RenderSession(ExitStack):
    def __enter__(self):
        self.enter_context(generation().use())
        return super().__enter__()

    def __init__(self, clock=_now):
        super().__init__()
        self.clock = clock
        self.output = Output()
        self.gui = self.enter_context(Browser())

    def __exit__(self, *exc):
        result = super().__exit__(*exc)
        if exc[0] is None:
            self.output.finish()
        return result

    def _pages(self, plan):
        template = plan.spec.template
        if template:
            config = template.configure(plan, clock=self.clock)
            pages = template.paginate(plan, config) if template.paginate else ((None, config),)
        else:
            pages = layout_pages(plan, self.gui.measure_grid)
        for number, content in pages:
            yield RenderPage(number, template, content, plan.request)

    def render(self, request):
        statement = number = None
        try:
            self.output.protect(request)
            for plan in make_plans(request):
                statement, number = plan.statement, None
                with closing(self._pages(plan)) as pages:
                    for page in pages:
                        number = page.number
                        self.output.save(plan, Page(number, partial(self.gui.render, page)))
                        number = None
                statement = None
            self.output.finish_request(request)
        except (OSError, ValueError, MemoryError, OverflowError) as exc:
            where = [f'{key} {value}' for key, value in (('item', request.index), ('statement', statement),
                                                        ('page', number)) if value is not None]
            message = str(exc)
            if isinstance(exc, (MemoryError, OverflowError)):
                message = 'image or numeric option too large. Reduce --scale or paginate the input'
            if request.index:
                fields = [f'{origin}.{key}' for key, origin in request.origins
                          if f"--{key.replace('_', '-')}" in message]
                if fields:
                    where.append(', '.join(fields))
            raise ValueError(': '.join((*where, message))) from exc
