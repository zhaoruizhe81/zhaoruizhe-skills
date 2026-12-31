"""Navicat SQL editor styles. The workspace plugin registers all database views."""
from pygments.style import Style
from pygments.token import Comment, Error, Keyword, Name, Number, Operator, String, Token

from scripts.apps.document import DARK, EDITOR, LIGHT, preset


class NavicatStyle(Style):
    background_color = "#ffffff"
    styles = {
        Token: "#000000", Keyword: "#0000ff", Keyword.Type: "#006699",
        Operator.Word: "#0000ff", Name.Function: "#800080", Name.Builtin: "#800080",
        Name.Quoted: "#004e75", String: "#a31515", Number: "#005f80",
        Comment: "#008000", Error: "#cc0000",
    }


class NavicatDarkStyle(Style):
    background_color = "#252526"
    styles = {
        Token: "#e0e0e0", Keyword: "#70b7ff", Keyword.Type: "#54c8bb",
        Operator.Word: "#70b7ff", Name.Function: "#d6a6ff", Name.Builtin: "#d6a6ff",
        Name.Quoted: "#9cdcfe", String: "#f1af84", Number: "#b5cea8",
        Comment: "#83b76b", Error: "#ff7676",
    }


PRESETS = {
    'navicat': preset('ffffff', '000000', '808080', LIGHT, 14, 2, EDITOR, NavicatStyle, default_lexer='mysql'),
    'navicat-dark': preset('252526', 'e0e0e0', '929292', DARK, 14, 2, EDITOR, NavicatDarkStyle, default_lexer='mysql'),
}
