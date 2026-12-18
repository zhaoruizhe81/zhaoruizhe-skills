"""按节点和连线 ID 比较两个 .ows 的语义差异，输出 JSON。"""
from ows_editor import main


if __name__ == '__main__':
    raise SystemExit(main('diff', __doc__))
