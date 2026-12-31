"""Style database messages and describe a query with its matching result."""

from .content.messages import messages
from .parsers import Span


def message_lines(text, suffix, theme):
    dark = sum(theme.background) < sum(theme.foreground)
    colors = {'error': (255, 118, 118) if dark else (193, 28, 28),
              'success': (118, 202, 133) if dark else (0, 120, 52)}
    return [[Span(line, colors.get(status, theme.foreground))] for line, status in messages(text, suffix)]


def query_result(query, result, scale, rule):
    return dict(kind='query-result', background=query['background'], query=query, result=result,
                gap=max(2, round(8 * scale)), thickness=max(1, round(scale)), rule=rule)
