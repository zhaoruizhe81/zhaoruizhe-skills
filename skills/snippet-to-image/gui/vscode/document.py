"""VS Code editor and terminal in dark and light variants."""
from pygments.style import Style
from pygments.token import Comment, Error, Keyword, Name, Number, Operator, String, Token

from scripts.apps.document import DARK, EDITOR, LIGHT, VSCodeLightStyle, preset, register_document


class VSCodeDarkStyle(Style):
    background_color = "#1e1e1e"
    styles = {
        Token: "#d4d4d4", Comment: "#6a9955", Keyword: "#569cd6",
        Keyword.Type: "#4ec9b0", Keyword.Namespace: "#c586c0",
        Operator.Word: "#569cd6", Name: "#9cdcfe", Name.Class: "#4ec9b0",
        Name.Function: "#dcdcaa", Name.Builtin: "#dcdcaa", Name.Tag: "#569cd6",
        String: "#ce9178", String.Escape: "#d7ba7d", Number: "#b5cea8",
        Error: "#f44747",
    }


PRESETS = {
    'vscode-dark': preset('1e1e1e', 'd4d4d4', '858585', DARK, 14, 3, EDITOR, VSCodeDarkStyle),
    'vscode-light': preset('ffffff', '000000', '237893', LIGHT, 14, 3, EDITOR, VSCodeLightStyle),
}


def register(registry):
    register_document(registry, 'vscode', ('editor', 'terminal'))
    registry.application('vscode', aliases=tuple(PRESETS))
