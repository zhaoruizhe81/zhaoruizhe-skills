"""只拦截可定位的已知引擎错误。保留字符偏移，不改写用户表达式。"""

import re


def _mask(text, language):
    tokens = r'//[^\n]*|/\*[\s\S]*?\*/|"(?:[^"]|"")*"'
    if language == 'DAX':
        tokens += r"|--[^\n]*|'(?:[^']|'')*'|\[(?:[^\]]|\]\])*\]"
    return re.sub(tokens, lambda m: re.sub(r'[^\n]', ' ', m[0]), text)


def _at(text, start):
    return f'第 {text.count(chr(10), 0, start) + 1} 行，第 {start - text.rfind(chr(10), 0, start)} 列'


def dax_issues(text):
    for match in re.finditer(r'\bVAR\s+(PreviousYear|Prediction)\b', _mask(text, 'DAX'), re.I):
        yield f'DAX {_at(text, match.start(1))} VAR {match[1]} 与保留名称冲突，可改用 VAR __{match[1]} 并更新引用'


def m_issues(text):
    masked = _mask(text, 'M')
    for table in re.finditer(r'\btype\s+table\s*\[([^\]]*)\]', masked):
        for token in re.finditer(r'=\s*(type\s+)(text|number|date|datetime|datetimezone|time|logical|duration|binary|any|Int64\.Type)\s*(?=,|$)', table[1]):
            yield f'M {_at(text, table.start(1) + token.start(1))} 类型声明多余 type，应写 [列 = {token[2]}]'
