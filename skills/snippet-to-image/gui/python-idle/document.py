"""Python IDLE syntax and shell transcript colors."""
from pygments.style import Style
from pygments.token import Comment, Error, Generic, Keyword, Name, Operator, String, Token

from scripts.apps.document import LIGHT, preset, register_document


class IDLEStyle(Style):
    background_color = "#ffffff"
    styles = {
        Token: "#000000", Comment: "#dd0000", Keyword: "#ff7700",
        Operator.Word: "#ff7700", Name.Builtin: "#900090",
        Name.Function: "#0000ff", Name.Class: "#0000ff", String: "#00aa00",
        Generic.Prompt: "#770000", Generic.Output: "#0000ff", Generic.Error: "#ff0000",
        Error: "#ff0000",
    }


PRESETS = {'python-idle': preset('ffffff', '000000', '808080', LIGHT, 13, 1,
                                 ('Courier New', 'Courier', 'Liberation Mono'), IDLEStyle)}


def _rules(view, values):
    yield ('mysql_table',), 'requires a plain text terminal'


def register(registry):
    register_document(registry, 'python-idle', ('editor', 'terminal'), prompt=False, mysql_table=False, rules=_rules)
