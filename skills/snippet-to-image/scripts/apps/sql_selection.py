"""SQL line selections shared by Access and SSMS."""
import re


def selection(value, count):
    if value is None:
        return None
    if not re.fullmatch(r'[1-9][0-9]*(?:-[1-9][0-9]*)?', value):
        raise ValueError('--highlight-lines expects FIRST-LAST or one line number')
    indices = list(map(int, value.split('-')))
    if not 1 <= indices[0] <= indices[-1] <= count:
        raise ValueError('--highlight-lines outside the query')
    return [indices[0], indices[-1]]
