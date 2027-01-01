# -*- coding: utf-8 -*-
"""Proteus 8.17 真机全自动驱动器（合成 + 原生 SDF 编译校验 + VSM 仿真 + 300 DPI PNG 导出）。

全闭环流水线：
1. 调用 `DsnBuilder` 基于本机 `.LIB` 与 A* 自动布线结果确定性合成目标 `.pdsprj`；
2. 启用 `SetProcessDpiAwareness(2)` 并拉起本机合法授权的 `PDS.EXE` 打开该 `.pdsprj`；
3. 通过标准 Win32 `WM_COMMAND` 驱动 Proteus 原生 `Tools -> Netlist Compiler (59)`
   编译输出纯文本 `.SDF` 网表（逻辑模式，完整展开器件引脚名与隐藏供电网）；
4. 调用 `sdf_verifier.verify_sdf_against_schematic()` 执行 100% 集合相等形式化校验；
5. 通过 `WM_COMMAND` 执行 `电气规则检测 (57)` 检查 ERC 0 错误；
6. 启动 VSM 实时交互仿真 (`576`) 运行指定时长（默认 2.2 秒）使时序电路进入动态工作状态，
   随后暂停仿真 (`581`)，调用 `Export Bitmap (22)` 导出 300 DPI 全彩位图并无损保存为 `.png`；
7. 停止仿真 (`582`)，保存工程 (`516`)，并以 `WM_CLOSE` 优雅退出 Proteus（零残留僵尸进程）。
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, List, Optional, Tuple

if TYPE_CHECKING:
    from PIL import Image
    from core.schematic import Schematic

from core.dsn_builder import DEFAULT_TEMPLATE_PDSPRJ, DsnBuilder
from core.sdf_verifier import VerificationResult


def _review_api():
    # 旧脚本可能只把 vendor/proteus-auto 加入搜索路径。
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    try:
        from proteus_compose import verify_review
        from proteus_compose.manifest_common import _filename
        return verify_review, _filename
    finally:
        sys.path.pop(0)


def _discover_pds_exe() -> str:
    env_home = os.environ.get("PROTEUS_HOME")
    candidates = []
    if env_home:
        candidates.append(os.path.join(env_home, "BIN", "PDS.EXE"))
    for drive in ("C:", "D:", "E:", "F:"):
        candidates.extend(
            [
                f"{drive}\\Proteus 8 Professional\\BIN\\PDS.EXE",
                f"{drive}\\Program Files (x86)\\Labcenter Electronics\\Proteus 8 Professional\\BIN\\PDS.EXE",
                f"{drive}\\Program Files\\Labcenter Electronics\\Proteus 8 Professional\\BIN\\PDS.EXE",
            ]
        )
    for c in candidates:
        if os.path.isfile(c):
            return c
    return candidates[0]


DEFAULT_PDS_EXE = _discover_pds_exe()

# Proteus 8.17 标准 Win32 窗口菜单命令消息 ID (WM_COMMAND)
CMD_EXPORT_BITMAP = 22
CMD_ERC_CHECK = 57
CMD_NETLIST_COMPILER = 59
CMD_SAVE_PROJECT = 516
CMD_RUN_SIM = 576
CMD_PAUSE_SIM = 581
CMD_STOP_SIM = 582


@dataclass
class BuildArtifacts:
    """单张原理图真机全自动构建后的完整交付产物。"""

    tag: str
    pdsprj_path: Path
    sdf_path: Path
    png_path: Path
    png_size: Tuple[int, int]
    sdf_result: VerificationResult
    erc_errors: int
    elapsed_sec: float
    erc_dir: Optional[Path] = None


class ProteusDriver:
    """Proteus 8.17 真机确定性驱动内核。"""

    def __init__(
        self,
        pds_exe: str | Path = DEFAULT_PDS_EXE,
        template_pdsprj: str | Path = DEFAULT_TEMPLATE_PDSPRJ,
    ) -> None:
        self.pds_exe = Path(pds_exe)
        if not self.pds_exe.is_file():
            raise FileNotFoundError(f"Proteus 主程序不存在: {self.pds_exe}")
        self.builder = DsnBuilder(template_pdsprj=template_pdsprj)
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass

    def build_and_verify(
        self,
        sch: Schematic,
        out_dir: str | Path,
        tag: str,
        sim_seconds: float = 2.2,
        max_retries: int = 2,
    ) -> BuildArtifacts:
        """端到端生成 `.pdsprj` -> 真机编译 `.SDF` 100% 校验 -> VSM 仿真 -> 导出 300 DPI `.png`。"""
        review, filename = _review_api()
        filename(tag, '/tag')
        if type(sim_seconds) not in (int, float) or not 0 < sim_seconds <= sys.float_info.max:
            raise ValueError('/sim_seconds 须为有限正数')
        if type(max_retries) is not int or max_retries < 1:
            raise ValueError('max_retries 须为正整数')
        from proteus_compose.project_transaction import process_lock
        from proteus_compose.session_journal import desktop_lock

        out_root = Path(out_dir)
        with process_lock(out_root), desktop_lock():
            return self._build_locked(sch, out_root, tag, sim_seconds, max_retries, review)

    def _build_locked(self, sch, out_root, tag, sim_seconds, max_retries, review):
        t0 = time.perf_counter()
        out_root.mkdir(parents=True, exist_ok=True)

        prj_path = out_root / f"{tag}.pdsprj"
        sdf_path = out_root / f"{tag}.SDF"
        bmp_path = out_root / f"{tag}.BMP"
        png_path = out_root / f"{tag}.png"
        for path in (prj_path, sdf_path, bmp_path, png_path):
            if path.exists() or path.is_symlink():
                raise FileExistsError(f'目标已存在，请使用新目录 {path}')

        # 1. 自动布局 + A* 自动避障布线
        if sch.routing is None:
            sch.layout_and_route()

        for attempt in range(1, max_retries + 1):
            # 2. 确定性合成 Proteus 8.17 .pdsprj (ROOT.DSN + ROOT.CDB)
            self.builder.build_pdsprj(sch, prj_path)
            if not prj_path.is_file() or prj_path.stat().st_size <= 5000:
                raise RuntimeError(f"生成的工程文件异常: {prj_path}")

            erc_dir = Path(tempfile.mkdtemp(prefix=f'{tag}-erc-', dir=out_root))
            try:
                start = time.time_ns()
                erc_errors, png_size = self._run_proteus_pipeline(
                    prj_path=prj_path,
                    sdf_path=sdf_path,
                    bmp_path=bmp_path,
                    png_path=png_path,
                    sim_seconds=sim_seconds,
                    erc_dir=erc_dir,
                )
                ver = review.inspect_sdf(prj_path, sch, {}, start)
                elapsed = round(time.perf_counter() - t0, 2)
                return BuildArtifacts(
                    tag=tag,
                    pdsprj_path=prj_path,
                    sdf_path=sdf_path,
                    png_path=png_path,
                    png_size=png_size,
                    sdf_result=ver,
                    erc_errors=erc_errors,
                    elapsed_sec=elapsed,
                    erc_dir=erc_dir,
                )
            except (ValueError, AssertionError, review.EvidenceMissing):
                raise
            except Exception:
                if attempt == max_retries:
                    raise
                for path in (prj_path, sdf_path, bmp_path, png_path):
                    if path.is_symlink():
                        raise FileExistsError(f'输出已变更 {path}') from None
                    if path.is_file():
                        path.rename(erc_dir / path.name)
                time.sleep(1.0)

    def _run_proteus_pipeline(
        self,
        prj_path: Path,
        sdf_path: Path,
        bmp_path: Path,
        png_path: Path,
        sim_seconds: float,
        erc_dir: Path,
    ) -> Tuple[int, Tuple[int, int]]:
        import win32con
        import win32gui
        proc = subprocess.Popen([str(self.pds_exe), str(prj_path)])
        try:
            hwnd = self._wait_main_window(proc, prj_path.stem, timeout=25.0)
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
            time.sleep(1.0)

            # A. 导出原生逻辑 SDF 纯文本网表
            self._export_sdf(hwnd, proc.pid, sdf_path)

            # B. 电气规则检查 (ERC)
            erc_errors = self._check_erc(hwnd, proc.pid, erc_dir)
            if type(erc_errors) is not int:
                review, _ = _review_api()
                raise review.EvidenceMissing(f'ERC 缺少错误计数，见 {erc_dir}')
            if erc_errors:
                raise ValueError(f'ERC 报告 {erc_errors} 个错误，见 {erc_dir}')
            if not win32gui.IsWindowEnabled(hwnd):
                review, _ = _review_api()
                raise review.EvidenceMissing('ERC 窗口尚未关闭')

            # C. 启动 VSM 实时仿真 -> 运行 sim_seconds 秒 -> 暂停
            win32gui.PostMessage(hwnd, win32con.WM_COMMAND, CMD_RUN_SIM, 0)
            time.sleep(sim_seconds)
            win32gui.PostMessage(hwnd, win32con.WM_COMMAND, CMD_PAUSE_SIM, 0)
            time.sleep(0.8)

            # D. 导出 300 DPI 当前页全彩仿真图
            png_size = self._export_300dpi_png(hwnd, proc.pid, bmp_path, png_path)

            # E. 停止仿真 -> 保存经过 Proteus 8.17 真机验证的工程 -> 优雅退出
            win32gui.PostMessage(hwnd, win32con.WM_COMMAND, CMD_STOP_SIM, 0)
            time.sleep(0.4)
            win32gui.PostMessage(hwnd, win32con.WM_COMMAND, CMD_SAVE_PROJECT, 0)
            time.sleep(0.8)
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            try:
                proc.wait(timeout=6.0)
            except subprocess.TimeoutExpired:
                # 若弹出“是否保存修改”对话框，点“否”或“是”关闭
                self._dismiss_save_prompts(proc.pid)
                try:
                    proc.wait(timeout=4.0)
                except subprocess.TimeoutExpired:
                    proc.terminate()
            return erc_errors, png_size
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3.0)
                except Exception:
                    proc.kill()

    @staticmethod
    def _wait_main_window(proc: subprocess.Popen, stem: str, timeout: float = 25.0) -> int:
        import win32con
        import win32gui
        import win32process
        deadline = time.time() + timeout
        while time.time() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"Proteus 异常提前退出，退出码: {hex(proc.poll() & 0xFFFFFFFF)}")

            found_main: List[int] = []
            found_err: List[Tuple[str, List[str]]] = []

            def cb(h: int, _extra: object) -> None:
                if not win32gui.IsWindowVisible(h):
                    return
                _, pid = win32process.GetWindowThreadProcessId(h)
                if pid != proc.pid:
                    return
                title = win32gui.GetWindowText(h)
                cls = win32gui.GetClassName(h)
                if "上传报告" in title:
                    win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
                    return
                if stem.lower() in title.lower() and "proteus" in title.lower():
                    found_main.append(h)
                elif cls == "#32770" and title:
                    msgs: List[str] = []

                    def ec(ch: int, _e2: object) -> None:
                        tx = win32gui.GetWindowText(ch)
                        if tx and tx[0] not in "\x97\x93\x9d\x87":
                            msgs.append(tx)

                    win32gui.EnumChildWindows(h, ec, None)
                    found_err.append((title, msgs))

            win32gui.EnumWindows(cb, None)
            if found_err:
                raise RuntimeError(f"Proteus 打开工程 {stem}.pdsprj 时弹出错误框: {found_err[0]}")
            if found_main:
                return found_main[0]
            time.sleep(0.3)

        raise TimeoutError(f"等待 Proteus 打开 {stem}.pdsprj 超时 ({timeout}s)")

    @staticmethod
    def _find_dialog(pid: int, title_exact: str, timeout: float = 6.0) -> int:
        import win32gui
        import win32process
        deadline = time.time() + timeout
        while time.time() < deadline:
            hits: List[int] = []

            def cb(h: int, _e: object) -> None:
                if not win32gui.IsWindowVisible(h):
                    return
                _, p = win32process.GetWindowThreadProcessId(h)
                if p == pid and win32gui.GetWindowText(h) == title_exact:
                    hits.append(h)

            win32gui.EnumWindows(cb, None)
            if hits:
                return hits[0]
            time.sleep(0.15)
        raise TimeoutError(f"未等到 Proteus 对话框: {title_exact}")

    def _export_sdf(self, hwnd: int, pid: int, sdf_path: Path) -> None:
        import win32con
        import win32gui
        import win32process
        win32gui.PostMessage(hwnd, win32con.WM_COMMAND, CMD_NETLIST_COMPILER, 0)
        dlg = self._find_dialog(pid, "Netlist Compiler", timeout=6.0)

        # 513=文件, 1025=逻辑的(含规范引脚名), 2560=SDF
        for cid in (513, 1025, 2560):
            ctrl = win32gui.GetDlgItem(dlg, cid)
            if ctrl:
                win32gui.SendMessage(ctrl, win32con.BM_CLICK, 0, 0)
                time.sleep(0.06)

        ok_btn = win32gui.GetDlgItem(dlg, 1)
        win32gui.PostMessage(ok_btn, win32con.BM_CLICK, 0, 0)

        # 等待“另存为”对话框并确认保存（默认文件名即为 <stem>.SDF）
        deadline = time.time() + 8.0
        while time.time() < deadline:
            if sdf_path.is_file() and sdf_path.stat().st_size > 100:
                time.sleep(0.3)
                return
            save_dlgs: List[int] = []

            def cb_s(h: int, _e: object) -> None:
                if not win32gui.IsWindowVisible(h) or h == hwnd or h == dlg:
                    return
                _, p = win32process.GetWindowThreadProcessId(h)
                if p == pid and win32gui.GetClassName(h) == "#32770":
                    save_dlgs.append(h)

            win32gui.EnumWindows(cb_s, None)
            for sd in save_dlgs:
                btn = win32gui.GetDlgItem(sd, 1)
                if btn:
                    win32gui.PostMessage(btn, win32con.BM_CLICK, 0, 0)
                time.sleep(0.25)
            time.sleep(0.2)

        if not sdf_path.is_file() or sdf_path.stat().st_size == 0:
            raise RuntimeError(f"未能通过 Proteus 导出原生 SDF 文件: {sdf_path}")

    @staticmethod
    def _check_erc(hwnd: int, pid: int, folder: Optional[Path] = None) -> int:
        """只从本轮 ERC 窗口读取完整汇总。自绘控件保留截图，用同版字形复判。"""
        import win32con as c
        import win32gui as gui
        review, _ = _review_api()
        from proteus_compose.desktop_windows import _owned_window, capture, wait_dialog

        gui.PostMessage(_owned_window(hwnd, pid), c.WM_COMMAND, CMD_ERC_CHECK, 0)
        dialog = wait_dialog(pid, 'ELECTRICAL RULES CHECK')
        time.sleep(.8)
        texts = []

        def collect(child, _):
            if gui.IsWindowVisible(child):
                texts.append(gui.GetWindowText(_owned_window(child, pid)))

        try:
            gui.EnumChildWindows(_owned_window(dialog, pid), collect, None)
            text = '\n'.join(texts)
            if folder is None:
                return review.erc_count(text, legacy=True)
            raw, image = folder / 'erc.txt', folder / 'erc.png'
            with raw.open('x', encoding='utf-8') as stream:
                stream.write(text)
            capture(dialog, pid, image)
            if 'ercerror' in ''.join(text.casefold().split()):
                count = review.erc_count(text, legacy=True)
                if count:
                    return count
            result = review.review_erc(image, raw)
            if result['status'] == 'pass':
                return result['errors']
            if result['status'] == 'fail':
                if result['numericCount']:
                    return result['numericCount']
                raise ValueError(result['reason'])
            raise review.EvidenceMissing(f"{result['reason']}，见 {folder}")
        finally:
            button = gui.GetDlgItem(_owned_window(dialog, pid), 145)
            gui.PostMessage(_owned_window(button, pid), c.BM_CLICK, 0, 0)
            time.sleep(.5)

    def _export_300dpi_png(
        self, hwnd: int, pid: int, bmp_path: Path, png_path: Path
    ) -> Tuple[int, int]:
        """调用 Export Bitmap (300 DPI, 当前页, 全彩显示)，导出并保存为 300 DPI PNG。"""
        import win32con
        import win32gui
        from PIL import Image, ImageGrab
        win32gui.PostMessage(hwnd, win32con.WM_COMMAND, CMD_EXPORT_BITMAP, 0)
        edlg = self._find_dialog(pid, "Export Bitmap", timeout=6.0)

        # 514=当前页 (Current Sheet), 1026=300 DPI, 1539=显示(全彩仿真颜色)
        for cid in (514, 1026, 1539):
            ctrl = win32gui.GetDlgItem(edlg, cid)
            if ctrl:
                win32gui.SendMessage(ctrl, win32con.BM_CLICK, 0, 0)
                time.sleep(0.06)

        # 点击确定 (ID=1)：Proteus 会将 300 DPI 位图渲染至剪贴板（或若勾选输出文件则落盘 BMP）
        ok_btn = win32gui.GetDlgItem(edlg, 1)
        win32gui.PostMessage(ok_btn, win32con.BM_CLICK, 0, 0)

        deadline = time.time() + 12.0
        while time.time() < deadline:
            if bmp_path.is_file() and bmp_path.stat().st_size > 10000:
                time.sleep(0.4)
                im = Image.open(bmp_path)
                out_im = self._format_as_canvas_screenshot(im)
                out_im.save(png_path, dpi=(300, 300))
                size = out_im.size
                im.close()
                bmp_path.unlink(missing_ok=True)
                return size
            if not win32gui.IsWindow(edlg):
                time.sleep(0.6)
                clip = ImageGrab.grabclipboard()
                if isinstance(clip, Image.Image) and clip.size[0] >= 1000:
                    out_im = self._format_as_canvas_screenshot(clip)
                    out_im.save(png_path, dpi=(300, 300))
                    return out_im.size
            time.sleep(0.2)

        raise RuntimeError(f"未能导出 300 DPI 位图至 {png_path}")

    @staticmethod
    def _format_as_canvas_screenshot(
        im: Image.Image,
        draw_grid: bool = True,
        crop_to_circuit: bool = True,
        margin_grids: int = 4,
    ) -> Image.Image:
        """将 Proteus 导出的 300 DPI 全页位图转化为与日常画布截图完全一致的样式：
        1. 自动剥离外圈残余边框并聚焦裁切至电路主体区域（四周保留 margin_grids 标准大格余量）；
        2. 在原生背景层 RGB(224, 224, 208) 上按 300 DPI 精确物理间距 (100 thou = 30 px, 原点 1665, 1260)
           还原 Proteus 编辑画布的 100 thou 细方格线与 500 thou 主网格线（100% 位于所有器件与导线底层）。
        """
        import numpy as np
        from PIL import Image
        rgb = im.convert("RGB")
        arr = np.array(rgb, dtype=np.uint8)
        h, w, _ = arr.shape
        bg = np.array([224, 224, 208], dtype=np.uint8)

        # Proteus 300 DPI 下 A4 图纸原点 (0,0) 对应的精确像素中心为 (1665, 1260)，1 格 (100 thou) = 30 px
        origin_x, origin_y, pitch = 1665, 1260, 30

        # 1. 在中心画布区域内定位电路主体的精确包围盒（忽略图纸最外圈 60px 可能存在的页面边线）
        inner_pad = 60
        fg_mask = np.any(arr != bg, axis=2)
        if h > inner_pad * 2 and w > inner_pad * 2:
            fg_mask[:inner_pad, :] = False
            fg_mask[h - inner_pad :, :] = False
            fg_mask[:, :inner_pad] = False
            fg_mask[:, w - inner_pad :] = False

        # 1.5 优化七段数码管熄灭笔画 (RGB 128,0,0) 与面板底色 (RGB 64,0,0) 的视觉对比度，使点亮笔画 (RGB 255,0,0) 清晰可辨
        seg_body = (arr[:, :, 0] == 64) & (arr[:, :, 1] == 0) & (arr[:, :, 2] == 0)
        if np.any(seg_body):
            bys, bxs = np.where(seg_body)
            sy0, sy1, sx0, sx1 = int(bys.min()), int(bys.max()), int(bxs.min()), int(bxs.max())
            sub = arr[sy0 : sy1 + 1, sx0 : sx1 + 1]
            unlit_seg = (sub[:, :, 0] == 128) & (sub[:, :, 1] == 0) & (sub[:, :, 2] == 0)
            sub[unlit_seg] = [80, 14, 14]
            arr[sy0 : sy1 + 1, sx0 : sx1 + 1] = sub

        # 2. 在背景层 (224, 224, 208) 绘制 Proteus 原生画布网格线
        if draw_grid:
            bg_mask = np.all(arr == bg, axis=2)
            minor_color = np.array([204, 204, 188], dtype=np.uint8)  # 100 thou 细网格线
            major_color = np.array([186, 186, 170], dtype=np.uint8)  # 500 thou (5格) 主网格线

            # 垂直网格线
            for x in range(origin_x % pitch, w, pitch):
                grid_idx = round((x - origin_x) / pitch)
                col_color = major_color if (grid_idx % 5 == 0) else minor_color
                m = bg_mask[:, x]
                arr[m, x] = col_color

            # 水平网格线
            for y in range(origin_y % pitch, h, pitch):
                grid_idx = round((origin_y - y) / pitch)
                row_color = major_color if (grid_idx % 5 == 0) else minor_color
                m = bg_mask[y, :]
                arr[y, m] = row_color

        # 3. 聚焦裁切到电路主体区域（对齐到整数网格线外扩 margin_grids 格 + 半格余量）
        if crop_to_circuit and np.any(fg_mask):
            ys, xs = np.where(fg_mask)
            pad_px = margin_grids * pitch + (pitch // 2)
            x0 = max(inner_pad, int(xs.min()) - pad_px)
            y0 = max(inner_pad, int(ys.min()) - pad_px)
            x1 = min(w - inner_pad, int(xs.max()) + pad_px)
            y1 = min(h - inner_pad, int(ys.max()) + pad_px)
            arr = arr[y0:y1, x0:x1]

        return Image.fromarray(arr, mode="RGB")

    @staticmethod
    def _dismiss_save_prompts(pid: int) -> None:
        import win32con
        import win32gui
        import win32process
        def cb(h: int, _e: object) -> None:
            if not win32gui.IsWindowVisible(h):
                return
            _, p = win32process.GetWindowThreadProcessId(h)
            if p == pid and win32gui.GetClassName(h) == "#32770":
                # IDYES=6, IDNO=7, IDOK=1
                for bid in (6, 1, 7):
                    btn = win32gui.GetDlgItem(h, bid)
                    if btn:
                        win32gui.PostMessage(btn, win32con.BM_CLICK, 0, 0)
                        return

        win32gui.EnumWindows(cb, None)
