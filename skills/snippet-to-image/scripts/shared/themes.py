"""Light editor themes shared by document presets and standalone workspaces."""
from pygments.style import Style
from pygments.token import Comment, Error, Keyword, Name, Number, Operator, String, Token

from scripts.apps.document import EDITOR, LIGHT, VSCodeLightStyle, preset


class NavicatStyle(Style):
    background_color = "#ffffff"
    styles = {
        Token: "#000000", Keyword: "#0000ff", Keyword.Type: "#006699",
        Operator.Word: "#0000ff", Name.Function: "#800080", Name.Builtin: "#800080",
        Name.Quoted: "#004e75", String: "#a31515", Number: "#005f80",
        Comment: "#008000", Error: "#cc0000",
    }


LIGHT_EDITOR = preset('ffffff', '000000', '237893', LIGHT, 14, 3, EDITOR, VSCodeLightStyle)
LIGHT_SQL = preset('ffffff', '000000', '808080', LIGHT, 14, 2, EDITOR, NavicatStyle, default_lexer='mysql')
