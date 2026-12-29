#!/usr/bin/env python3
"""兼容命令行、import pbipgen 和 from scripts import pbipgen。"""

if __package__:
    from .pbip.api import *
else:
    from pbip.api import *


if __name__ == '__main__':
    main()
