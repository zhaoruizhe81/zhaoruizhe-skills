using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;

namespace Pbi {
    public static class DesktopSession {
        [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
        [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint thread);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)]
        static extern bool GetUserObjectInformation(IntPtr h, int index, out int value, int size, out int needed);
        [DllImport("wtsapi32.dll", CharSet=CharSet.Unicode)]
        static extern bool WTSQuerySessionInformation(IntPtr server, int session, int key, out IntPtr data, out int size);
        [DllImport("wtsapi32.dll")] static extern void WTSFreeMemory(IntPtr data);

        public static bool Interactive(int session) {
            const int UOI_IO = 6, WTSConnectState = 8, WTSActive = 0;
            var desktop = GetThreadDesktop(GetCurrentThreadId());
            if (session <= 0 || !Environment.UserInteractive || desktop == IntPtr.Zero ||
                !GetUserObjectInformation(desktop, UOI_IO, out int active, sizeof(int), out _) || active == 0)
                return false;
            // 本机未启动远程桌面服务时，WTS 可能不可查询，仍可使用本地交互桌面。
            if (!WTSQuerySessionInformation(IntPtr.Zero, session, WTSConnectState, out IntPtr data, out int size))
                return true;
            try { return size >= sizeof(int) && Marshal.ReadInt32(data) == WTSActive; }
            finally { WTSFreeMemory(data); }
        }
    }

    public static class RefreshCapture {
        [StructLayout(LayoutKind.Sequential)]
        struct Rect { public int Left, Top, Right, Bottom; }
        delegate bool EnumProc(IntPtr h, IntPtr data);
        [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc proc, IntPtr data);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out Rect bounds);
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int pid);

        [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);

        // 只请求本轮宿主自己绘制窗口，绝不从屏幕复制遮挡者的像素。
        public static bool Render(IntPtr h, int pid, IntPtr dc) {
            if (h == IntPtr.Zero || !IsWindowVisible(h)) return false;
            GetWindowThreadProcessId(h, out int owner);
            if (owner != pid || !PrintWindow(h, dc, 2)) return false;
            GetWindowThreadProcessId(h, out owner);
            return owner == pid;
        }

        // 找到覆盖截图区域的最上层窗口。遮挡或归属不明时只留 UIA 文字。
        public static bool CanCapture(IntPtr host, int pid, int x, int y, int width, int height) {
            if (host == IntPtr.Zero || width <= 0 || height <= 0) return false;
            bool clear = false;
            EnumWindows((h, _) => {
                if (!IsWindowVisible(h)) return true;
                if (!GetWindowRect(h, out Rect r)) return false;
                if (r.Right <= x || x + width <= r.Left || r.Bottom <= y || y + height <= r.Top) return true;
                GetWindowThreadProcessId(h, out int owner);
                clear = h == host && owner == pid && r.Left <= x && x + width <= r.Right &&
                        r.Top <= y && y + height <= r.Bottom;
                return false;
            }, IntPtr.Zero);
            return clear;
        }
    }

    // 只处理本次 Desktop 实例的系统“另存为”对话框。菜单由 UIA 操作。
    public sealed class SaveDialog {
        delegate bool EnumProc(IntPtr h, IntPtr data);
        [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc proc, IntPtr data);
        [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr h, EnumProc proc, IntPtr data);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
        [DllImport("user32.dll")] static extern bool IsChild(IntPtr parent, IntPtr child);
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int pid);
        [DllImport("user32.dll")] static extern int GetDlgCtrlID(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr GetParent(IntPtr h);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder text, int size);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder text, int size);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr SendMessageTimeout(
            IntPtr h, int message, IntPtr w, IntPtr l, uint flags, uint timeout, out IntPtr result);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr SendMessageTimeout(
            IntPtr h, int message, IntPtr w, StringBuilder l, uint flags, uint timeout, out IntPtr result);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern bool PostMessage(IntPtr h, int message, IntPtr w, IntPtr l);

        const int WM_GETTEXT=0xD, WM_COMMAND=0x111, CBN_SELENDOK=9, IDOK=1;
        const int CB_GETCOUNT=0x146, CB_GETCURSEL=0x147, CB_GETLBTEXT=0x148, CB_GETLBTEXTLEN=0x149, CB_SETCURSEL=0x14E;
        readonly IntPtr dialog, edit, address, type, save;
        readonly int pid;

        static string ClassName(IntPtr h) {
            var name = new StringBuilder(256);
            GetClassName(h, name, name.Capacity);
            return name.ToString();
        }

        static bool Matches(IntPtr h, int pid) {
            GetWindowThreadProcessId(h, out int owner);
            if (owner != pid || !IsWindowVisible(h) || ClassName(h) != "#32770") return false;
            var title = new StringBuilder(128);
            GetWindowText(h, title, title.Capacity);
            return title.ToString() == "另存为" || title.ToString() == "Save As";
        }

        public static SaveDialog Find(int pid) {
            var windows = new List<IntPtr>();
            EnumWindows((h, _) => { if (Matches(h, pid)) windows.Add(h); return true; }, IntPtr.Zero);
            if (windows.Count == 0) return null;
            if (windows.Count > 1) throw new InvalidOperationException("出现多个另存为对话框");
            var d = new SaveDialog(windows[0], pid);
            return d.Ready() ? d : null;
        }

        SaveDialog(IntPtr window, int processId) {
            dialog = window;
            pid = processId;
            var controls = new List<IntPtr>();
            EnumChildWindows(dialog, (h, _) => { if (IsWindowVisible(h)) controls.Add(h); return true; }, IntPtr.Zero);
            // 地址栏和文件名编辑框共用 1001，文件名组合框和类型组合框也共用编号。
            edit = controls.SingleOrDefault(h => GetDlgCtrlID(h) == 1001 && ClassName(h) == "Edit");
            address = controls.SingleOrDefault(h => GetDlgCtrlID(h) == 1001 && ClassName(h) == "ToolbarWindow32");
            save = controls.SingleOrDefault(h => GetDlgCtrlID(h) == IDOK && ClassName(h) == "Button" && GetParent(h) == dialog);
            type = controls.SingleOrDefault(h => ClassName(h) == "ComboBox" && h != GetParent(edit));
        }

        bool Ready() {
            return Matches(dialog, pid) && IsWindowEnabled(dialog) &&
                new[] {edit, address, type, save}.All(h => IsChild(dialog, h) && IsWindowVisible(h)) &&
                IsWindowEnabled(type) && IsWindowEnabled(save);
        }

        static long Send(IntPtr h, int msg, int w=0, IntPtr l=default(IntPtr)) {
            if (SendMessageTimeout(h, msg, (IntPtr)w, l, 2, 2000, out IntPtr result) == IntPtr.Zero)
                throw new InvalidOperationException("另存为控件未响应");
            return result.ToInt64();
        }

        static string Text(IntPtr h, int index=-1) {
            long size = index < 0 ? 32768 : Send(h, CB_GETLBTEXTLEN, index) + 1;
            if (size < 1 || size > 32768) throw new InvalidOperationException("保存类型文本异常");
            var text = new StringBuilder((int)size);
            if (SendMessageTimeout(h, index < 0 ? WM_GETTEXT : CB_GETLBTEXT,
                    (IntPtr)(index < 0 ? text.Capacity : index), text, 2, 2000, out IntPtr count) == IntPtr.Zero || count.ToInt64() < 0)
                throw new InvalidOperationException("另存为文本读取失败");
            return text.ToString();
        }

        public void SelectType(string extension) {
            if (!Ready()) throw new InvalidOperationException("另存为对话框已变化");
            long count = Send(type, CB_GETCOUNT);
            if (count < 1 || count > 100) throw new InvalidOperationException("保存类型列表异常");
            var pattern = new Regex(@"\*" + Regex.Escape(extension) + @"(?=\s|\)|$)", RegexOptions.IgnoreCase);
            var indices = Enumerable.Range(0, (int)count).Where(i => pattern.IsMatch(Text(type, i))).ToArray();
            if (indices.Length != 1) throw new InvalidOperationException("未找到唯一保存类型 " + extension);
            if (Send(type, CB_SETCURSEL, indices[0]) != indices[0]) throw new InvalidOperationException("设置保存类型失败");
            // CB_SETCURSEL 不会通知 Desktop 切换序列化格式。通知必须发给组合框的直接父窗口。
            Send(GetParent(type), WM_COMMAND, (CBN_SELENDOK << 16) | (GetDlgCtrlID(type) & 0xffff), type);
        }

        public bool HasExtension(string extension) {
            return Ready() && Text(edit).EndsWith(extension, StringComparison.OrdinalIgnoreCase);
        }

        public void Submit(string target) {
            if (!Ready()) throw new InvalidOperationException("另存为对话框已变化");
            var directory = Regex.Replace(Text(address), @"^(地址|Address)\s*[:：]\s*", "");
            string name = Text(edit);
            int current = (int)Send(type, CB_GETCURSEL);
            if (current < 0 || !Regex.IsMatch(Text(type, current), @"\*" + Regex.Escape(Path.GetExtension(target)) + @"(?=\s|\)|$)", RegexOptions.IgnoreCase))
                throw new InvalidOperationException("另存为类型回读不符");
            if (!String.Equals(directory, Path.GetDirectoryName(target), StringComparison.OrdinalIgnoreCase) ||
                !String.Equals(name, Path.GetFileName(target), StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException($"另存目标不符，实际目录 {directory}，文件名 {name}，预期 {target}");
            if (File.Exists(target) || Directory.Exists(target)) throw new IOException("目标已存在 " + target);
            if (!PostMessage(dialog, WM_COMMAND, (IntPtr)IDOK, save)) throw new InvalidOperationException("提交另存为失败");
        }

        public bool Closed { get { return !Matches(dialog, pid); } }
    }
}
