"""Navicat SQL editor styles. The workspace plugin registers all database views."""
from pygments.style import Style
from pygments.token import Comment, Error, Keyword, Name, Number, Operator, String, Token

from scripts.apps.document import DARK, EDITOR, preset
from scripts.shared.themes import LIGHT_SQL, NavicatStyle


class NavicatDarkStyle(Style):
    background_color = "#252526"
    styles = {
        Token: "#e0e0e0", Keyword: "#70b7ff", Keyword.Type: "#54c8bb",
        Operator.Word: "#70b7ff", Name.Function: "#d6a6ff", Name.Builtin: "#d6a6ff",
        Name.Quoted: "#9cdcfe", String: "#f1af84", Number: "#b5cea8",
        Comment: "#83b76b", Error: "#ff7676",
    }


PRESETS = {
    'navicat': LIGHT_SQL,
    'navicat-dark': preset('252526', 'e0e0e0', '929292', DARK, 14, 2, EDITOR, NavicatDarkStyle, default_lexer='mysql'),
}
