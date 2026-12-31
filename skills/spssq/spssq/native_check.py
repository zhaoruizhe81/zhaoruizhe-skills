"""Compare a new SPV copy with IBM's Viewer. Never edit an input document."""

import shutil
import uuid
from pathlib import Path

from .errors import AppError
from .spv import inspect_spv
from .workflow import digest, write


def _check(ok, message):
    if not ok:
        raise AppError(5, message)


def _properties(result):
    return [{k: v for k, v in obj.items() if k not in ("before", "png")} for obj in result["objects"]]


def verify(run, source, directory, edit):
    from .render_check import verify as verify_render

    run.check_files()
    run.viewer()
    if (
        run.s.get("edit_state") not in (None, "clean", "saved")
        or run.s.get("dialog")
        or run.s.get("submission") == "submission_unknown"
    ):
        raise AppError(4, "请先处理现有对话框、未保存数据或待确认的提交")
    sha = digest(source)
    inventory = inspect_spv(source)
    directory.mkdir(parents=True, exist_ok=False)
    root = directory.resolve()
    copy = root / ("check_" + uuid.uuid4().hex + ".spv")
    shutil.copyfile(source, copy)
    _check(digest(copy) == sha, "验收副本与源 SPV 不一致")
    result = run.ibm("verify", file=str(copy), native_report=True, edit_copy=edit, render=True)
    write(root / "items.json", result)
    expected = [(x["kind"], x["index"]) for x in result["items"] if x["kind"] in ("pivot", "chart")]
    _check(
        expected == [(x["kind"], x["index"]) for x in result["objects"]],
        "IBM 返回的表格或图表详情不完整",
    )
    for kind, key in (("pivot", "tables"), ("chart", "charts")):
        count = sum(x["kind"] == kind for x in result["items"])
        _check(count == inventory["counts"][key], f"IBM 查看器读取的 {key} 数量与文件清单不一致")
    charts = iter(x for x in inventory["items"] if x["kind"] == "chart")
    renders = []
    for obj in result["objects"]:
        if edit:
            prop = "width" if obj["kind"] == "chart" else "background"
            _check("before" in obj and obj.get(prop) != obj["before"], "对象修改未生效")
        if obj["kind"] == "chart":
            _check(obj.get("png") == f"chart-{obj['index']}.png", "图表导出路径不符")
            if edit:
                _check(obj.get("editable") is True, "IBM 未将该图表标记为可编辑")
            chart = next(charts)
            renders.append(
                dict(
                    verify_render(source, chart["index"], root / obj["png"], native=True),
                    viewer_index=obj["index"],
                    png=obj["png"],
                )
            )
    if edit:
        saved = Path(result["saved"])
        _check(saved == root / ("edited_" + copy.name), "复验路径不匹配")
        reopened = run.ibm("verify", file=str(saved), native_report=True)
        write(root / "reopened.json", reopened)
        _check(reopened["items"] == result["items"], "重新打开后输出项或表格内容变化")
        _check(_properties(reopened) == _properties(result), "另存后表格底色或图表尺寸未保留")
    _check(sha == digest(copy) == digest(source), "原始 SPV 或初始验收副本在测试中发生变化")
    if renders:
        for chart in renders:
            _check(
                chart["spv_sha256"] == sha and digest(root / chart["png"]) == chart["png_sha256"],
                "验收期间图表 PNG 或 SPV 发生变化",
            )
        write(root / "renders.json", renders)
    return dict(
        opened=True,
        edited_and_reopened=edit,
        sha256=sha,
        directory=str(root),
        objects=result["objects"],
        renders=renders,
        validated=False,
    )
