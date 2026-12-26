# Shared desktop primitives. Enumerate native PT windows before touching UIA:
# walking the desktop UIA tree can block on unrelated Java/Swing applications.
if (-not ('PtCtl.Native' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
using System.Collections.Generic;

namespace PtCtl {
    public class Window {
        public IntPtr Handle;
        public int ProcessId;
        public string Title, ClassName;
    }

    public static class Native {
        delegate bool EnumProc(IntPtr h, IntPtr data);
        public struct Rect { public int Left, Top, Right, Bottom; }
        struct Point { public int X, Y; }
        [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc callback, IntPtr data);
        [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr parent, EnumProc callback, IntPtr data);
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out int id);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowTextLength(IntPtr h);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
        [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
        [DllImport("user32.dll")] static extern int GetDlgCtrlID(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h, uint flags);
        [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point point);
        [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
        [DllImport("user32.dll")] static extern void mouse_event(uint flags, uint x, uint y, uint data, UIntPtr extra);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr SendMessageTimeout(IntPtr h, uint msg, IntPtr w, string text, uint flags, uint ms, out UIntPtr result);
        [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern IntPtr SendMessageTimeout(IntPtr h, uint msg, IntPtr w, StringBuilder text, uint flags, uint ms, out UIntPtr result);
        [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
        [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out Rect r);
        [DllImport("user32.dll")] public static extern bool IsWindowEnabled(IntPtr h);
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern bool ShowWindowAsync(IntPtr h, int cmd);
        [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] static extern bool BringWindowToTop(IntPtr h);
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);

        static int OwnerId(IntPtr h) {
            int id;
            return GetWindowThreadProcessId(h, out id) == 0 ? 0 : id;
        }
        static string ClassName(IntPtr h) {
            var text = new StringBuilder(256);
            GetClassName(h, text, text.Capacity);
            return text.ToString();
        }
        public static Window[] Visible(int[] ids) {
            var result = new List<Window>();
            if (!EnumWindows((h, data) => {
                int id = OwnerId(h);
                if (Array.IndexOf(ids, id) >= 0 && IsWindowVisible(h)) {
                    var text = new StringBuilder(GetWindowTextLength(h) + 2);
                    GetWindowText(h, text, text.Capacity);
                    result.Add(new Window { Handle=h, ProcessId=id, Title=text.ToString(), ClassName=ClassName(h) });
                }
                return true;
            }, IntPtr.Zero)) throw new InvalidOperationException("ENUM-WINDOWS");
            return result.ToArray();
        }
        static bool Usable(Window win) {
            return OwnerId(win.Handle) == win.ProcessId && IsWindowVisible(win.Handle) && IsWindowEnabled(win.Handle);
        }
        public static void Focus(Window win) {
            if (!Usable(win)) throw new InvalidOperationException("WINDOW-BLOCKED");
            if (IsIconic(win.Handle)) ShowWindowAsync(win.Handle, 9); // SW_RESTORE
            ShowWindowAsync(win.Handle, 3); // SW_MAXIMIZE
            BringWindowToTop(win.Handle);
            SetForegroundWindow(win.Handle);
        }
        public static bool Click(Window win, int x, int y) {
            if (!Usable(win) || GetForegroundWindow() != win.Handle || !SetCursorPos(x, y)) return false;
            var hit = WindowFromPoint(new Point { X=x, Y=y });
            if (OwnerId(hit) != win.ProcessId || GetAncestor(hit, 2) != win.Handle || GetForegroundWindow() != win.Handle) return false;
            mouse_event(2, 0, 0, 0, UIntPtr.Zero);
            mouse_event(4, 0, 0, 0, UIntPtr.Zero);
            return true;
        }
        static IntPtr Control(Window dialog, string cls, int id) {
            var hits = new List<IntPtr>();
            EnumChildWindows(dialog.Handle, (h, data) => {
                if (OwnerId(h) == dialog.ProcessId && GetDlgCtrlID(h) == id && ClassName(h) == cls &&
                    IsWindowVisible(h) && IsWindowEnabled(h)) hits.Add(h);
                return true;
            }, IntPtr.Zero);
            return hits.Count == 1 ? hits[0] : IntPtr.Zero;
        }
        public static bool SubmitFile(Window dialog, string path) {
            if (!Usable(dialog)) return false;
            var edit = Control(dialog, "Edit", 1148);
            var ok = Control(dialog, "Button", 1);
            if (edit == IntPtr.Zero || ok == IntPtr.Zero) return false;
            UIntPtr result;
            // WM_SETTEXT, then WM_GETTEXT. Do not submit a truncated or replaced path.
            if (SendMessageTimeout(edit, 12, IntPtr.Zero, path, 34, 1000, out result) == IntPtr.Zero || result == UIntPtr.Zero) return false;
            System.Threading.Thread.Sleep(300);
            var text = new StringBuilder(path.Length + 2);
            if (SendMessageTimeout(edit, 13, (IntPtr)text.Capacity, text, 34, 1000, out result) == IntPtr.Zero || text.ToString() != path) return false;
            return Usable(dialog) && Control(dialog, "Edit", 1148) == edit && Control(dialog, "Button", 1) == ok &&
                PostMessage(ok, 0x00F5, IntPtr.Zero, IntPtr.Zero); // BM_CLICK
        }
    }
}
'@
}

function Resolve-PtPath([string]$Path) {
    $file = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if ($file -isnot [IO.FileInfo] -or $file.Extension -ine '.pkt') { throw "NOFILE PATH=$Path" }
    return [IO.Path]::GetFullPath($file.FullName)
}

function Test-PtTitle([string]$Title, [string]$FullPath) {
    $prefix = 'Cisco Packet Tracer - '
    if (-not $Title.StartsWith($prefix, [StringComparison]::Ordinal)) { return $false }
    $raw = $Title.Substring($prefix.Length)
    if ($raw -notmatch '^(?:[a-z]:[\\/]|[\\/]{2}[^\\/]+[\\/])') { return $false }
    try { return [string]::Equals([IO.Path]::GetFullPath($raw), $FullPath, [StringComparison]::OrdinalIgnoreCase) }
    catch { return $false }
}

function Get-PtWindows {
    # PT 9 also starts a --progress-bar-server without a main window.
    $ids = @(Get-Process -Name PacketTracer -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
    if ($ids.Count) { [PtCtl.Native]::Visible([int[]]$ids) }
}

function Assert-PtStartup($Windows, [int]$ProcessId = 0) {
    foreach ($dialog in $Windows) {
        if ($ProcessId -and $dialog.ProcessId -ne $ProcessId) { continue }
        if ($dialog.Title -cne 'PacketTracer DLL Verification Failed') { continue }

        # The native title is conclusive. Give UIA at most one second to add
        # the actual DLL name, even if the provider is stuck during startup.
        $message = "STARTUP-DIALOG PID=$($dialog.ProcessId) HWND=$($dialog.Handle) TITLE=[$($dialog.Title)]"
        $readText = {
            param($window)
            $ErrorActionPreference = 'Stop'
            Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
            $ae = [System.Windows.Automation.AutomationElement]
            $root = $ae::FromHandle($window.Handle)
            if ($root.Current.ProcessId -ne $window.ProcessId -or $root.Current.Name -cne $window.Title) { return }
            $text = [System.Windows.Automation.PropertyCondition]::new($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Text)
            foreach ($item in $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $text)) {
                if ($item.Current.ProcessId -eq $window.ProcessId) { $item.Current.Name }
            }
        }
        $reader = $pending = $null
        try {
            $reader = [powershell]::Create()
            $pending = $reader.AddScript($readText.ToString()).AddArgument($dialog).BeginInvoke()
            if ($pending.AsyncWaitHandle.WaitOne(1000)) {
                $detail = (($reader.EndInvoke($pending) -join ' ') -replace '\s+', ' ').Trim()
                if ($detail) { $message += " TEXT=[$detail]" }
            }
        } catch { } finally {
            if ($pending -and -not $pending.IsCompleted) { $null = $reader.BeginStop($null, $null) }
            elseif ($reader) { $reader.Dispose() }
        }
        throw $message
    }
}

function Get-PtOwner([int]$ProcessId, [long]$Handle) {
    if ($ProcessId -eq 0 -and $Handle -eq 0) { return }
    if ($ProcessId -le 0 -or $Handle -le 0) { throw 'EXPECTED-PID-AND-HWND' }
    return [pscustomobject]@{ProcessId=$ProcessId; Handle=[IntPtr]$Handle}
}

function Get-PtMain($Windows, $Expected = $null) {
    $mains = @($Windows | Where-Object {
        $_.Title -ceq 'Cisco Packet Tracer' -or $_.Title.StartsWith('Cisco Packet Tracer - ', [StringComparison]::Ordinal)
    })
    if ($mains.Count -gt 1) { throw "AMBIGUOUS MAIN=$($mains.Count) PID=$($mains.ProcessId -join ',')" }
    if ($mains.Count -eq 0) {
        if ($Expected) { throw "WINDOW-LOST PID=$($Expected.ProcessId) HWND=$($Expected.Handle)" }
        return
    }
    $main = $mains[0]
    if ($Expected -and ($Expected.ProcessId -ne $main.ProcessId -or $Expected.Handle -ne $main.Handle)) {
        throw "WINDOW-CHANGED PID=$($main.ProcessId) HWND=$($main.Handle)"
    }
    return $main
}

function Assert-PtClear($Windows, $Main) {
    $others = @($Windows | Where-Object { $_.Handle -ne $Main.Handle })
    if ($others.Count) { throw "DIALOG PID=$($others.ProcessId -join ',') TITLE=[$($others.Title -join ' | ')]" }
    if (-not [PtCtl.Native]::IsWindowEnabled($Main.Handle)) { throw 'WINDOW-BLOCKED' }
}

# Only callers that have just requested a save may wait for this helper window.
function Test-PtSaveProgress($Window) {
    return [string]::Equals($Window.Title, 'Please wait. Saving file...', [StringComparison]::Ordinal)
}

function Find-PtWindow([string]$Like, [int]$RetrySec = 0) {
    $watch = [Diagnostics.Stopwatch]::StartNew()
    do {
        $windows = @(Get-PtWindows)
        $main = Get-PtMain $windows
        $hits = @($windows | Where-Object { $_.Title -like $Like })
        if ($hits.Count -gt 1 -or ($main -and $hits.Count -and $hits[0].ProcessId -ne $main.ProcessId)) {
            throw "AMBIGUOUS LIKE=$Like COUNT=$($hits.Count)"
        }
        if ($main -and $hits.Count -eq 1) { return $hits[0] }
        if ($watch.Elapsed.TotalSeconds -ge $RetrySec) { throw "NOWINDOW LIKE=$Like" }
        Start-Sleep -Milliseconds 250
    } while ($true)
}

function Assert-PtWindow($Target, [string]$Like, [switch]$Foreground) {
    $current = Find-PtWindow $Like
    if ($current.ProcessId -ne $Target.ProcessId -or $current.Handle -ne $Target.Handle -or
        $current.Title -cne $Target.Title -or -not [PtCtl.Native]::IsWindowEnabled($Target.Handle)) { throw 'WINDOW-CHANGED' }
    if ($Foreground -and [PtCtl.Native]::GetForegroundWindow() -ne $Target.Handle) { throw 'NOT-FOREGROUND' }
}

function Set-PtForeground($Target, [int]$SettleMs) {
    [PtCtl.Native]::Focus($Target)
    Start-Sleep -Milliseconds $SettleMs
    if ([PtCtl.Native]::GetForegroundWindow() -ne $Target.Handle) { throw 'NOT-FOREGROUND' }
}

function Write-PtWindow($Target) {
    "PID=$($Target.ProcessId)"
    "HWND=$($Target.Handle)"
    "TITLE=$($Target.Title)"
    'FOREGROUND=True'
}
