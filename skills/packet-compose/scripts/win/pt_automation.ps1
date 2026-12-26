# Keep UIA discovery off the caller's window loop. Qt's modal Open action can
# outlive the script and must not hold a PowerShell pipeline open on shutdown.
function Start-PtAction($Target, [hashtable]$Request) {
    $state = [hashtable]::Synchronized(@{ Acting=$false; Cancelled=$false })
    if ($Request.OpenFile) { $state.CancelOpen = [Threading.CancellationTokenSource]::new() }
    $worker = {
        param($root, $target, $request, $state)
        $ErrorActionPreference = 'Stop'
        . (Join-Path $root 'pt_windows.ps1')
        Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
        $ae = [System.Windows.Automation.AutomationElement]
        $scope = [System.Windows.Automation.TreeScope]
        $any = [System.Windows.Automation.Condition]::TrueCondition
        $win = $ae::FromHandle($target.Handle)
        if ($win.Current.ProcessId -ne $target.ProcessId) { throw 'WRONG-PROCESS UIA window' }

        # Some Qt dialogs have a disabled proxy and one enabled depth-1 node.
        # Only consider aliases of the already unique native window in this PID.
        if (-not $win.Current.IsEnabled -and -not $request.OpenFile) {
            $main = Get-PtMain @(Get-PtWindows)
            if (-not $main -or $main.ProcessId -ne $target.ProcessId) { throw 'WINDOW-CHANGED' }
            $parent = $ae::FromHandle($main.Handle)
            $aliases = @($parent.FindAll($scope::Children, $any) | Where-Object {
                $info = $_.Current
                $info.IsEnabled -and $info.ProcessId -eq $target.ProcessId -and $info.Name -ceq $target.Title -and
                    ($info.NativeWindowHandle -eq 0 -or $info.NativeWindowHandle -eq $target.Handle.ToInt64())
            })
            if ($aliases.Count -ne 1) { throw "AMBIGUOUS UIA window COUNT=$($aliases.Count)" }
            $win = $aliases[0]
        }
        if (-not $win.Current.IsEnabled) { throw 'WINDOW-BLOCKED' }

        $name = $request.Name
        $byName = [System.Windows.Automation.PropertyCondition]::new($ae::NameProperty, $name)
        if ($request.OpenFile) {
            $button = [System.Windows.Automation.PropertyCondition]::new($ae::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
            $cond = [System.Windows.Automation.AndCondition]::new($byName, $button)
        } elseif ($request.AutoId) {
            $cond = [System.Windows.Automation.PropertyCondition]::new($ae::AutomationIdProperty, $request.AutoId)
        } elseif ($name -match '[*?]') { $cond = $any }
        else { $cond = $byName }

        $index = [Math]::Max(0, [int]$request.Index)
        do {
            $hits = @($win.FindAll($scope::Descendants, $cond) | Where-Object {
                $item = $_.Current
                $item.ProcessId -eq $target.ProcessId -and $item.IsEnabled -and $item.Name -like $name
            })
            if ($hits.Count -gt 1 -and $request.Index -lt 0) { throw "AMBIGUOUS element='$name' COUNT=$($hits.Count)" }
            if ($hits.Count -gt $index) { break }
            if ($request.OpenFile -or $state.Cancelled) { throw "NOELEMENT name='$name'" }
            Start-Sleep -Milliseconds 200
        } while ($true)

        $el = $hits[$index]
        $info = $el.Current
        if ($request.OpenFile) {
            # Bind the CLR method directly. A PowerShell scriptblock cannot run
            # on a thread-pool thread without an associated runspace.
            $pattern = $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
            $invoke = [Delegate]::CreateDelegate([System.Action], $pattern, 'Invoke')
            $windows = @(Get-PtWindows)
            $main = Get-PtMain $windows $target
            if ($target.Title -cne $main.Title) { throw 'WINDOW-CHANGED' }
            Assert-PtClear $windows $main
            if ($state.Cancelled) { throw 'CANCELLED' }
            $state.OpenTask = [Threading.Tasks.Task]::Run($invoke, $state.CancelOpen.Token)
            $state.Acting = $true
            return
        }
        Assert-PtWindow $target $request.Like
        if ($state.Cancelled) { throw 'CANCELLED' }
        $state.Acting = $true
        switch ($request.Action) {
            'invoke'   { $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }
            'toggle'   { $el.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern).Toggle() }
            'expand'   { $el.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern).Expand() }
            'setvalue' { $el.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue($request.Value) }
            'focus'    { $el.SetFocus() }
            'click'    {
                $rect = $info.BoundingRectangle
                if ($info.IsOffscreen -or $rect.IsEmpty) { throw 'OFFSCREEN' }
                $x = [int]($rect.Left + $rect.Width / 2)
                $y = [int]($rect.Top + $rect.Height / 2)
                if (-not [PtCtl.Native]::Click($target, $x, $y)) { throw 'CLICK-BLOCKED' }
            }
        }
        "DONE action=$($request.Action) name='$($info.Name)' type=$($info.ControlType.ProgrammaticName) autoid=$($info.AutomationId)"
    }
    $ps = [powershell]::Create()
    $null = $ps.AddScript($worker.ToString()).AddArgument($PSScriptRoot).AddArgument($Target).AddArgument($Request).AddArgument($state)
    return [pscustomobject]@{ Shell=$ps; State=$state; Async=$ps.BeginInvoke(); Complete=$false }
}

function Receive-PtAction($Job) {
    if ($Job.Complete -or -not $Job.Async.IsCompleted) { return }
    $open = $Job.State.OpenTask
    if ($open -and -not $open.IsCompleted) { return }
    try {
        $output = $Job.Shell.EndInvoke($Job.Async)
        if ($Job.Shell.Streams.Error.Count) { throw $Job.Shell.Streams.Error[0] }
        if (-not $Job.State.Acting) { throw 'NO-ACTION' }
        if ($open -and $open.IsFaulted) { throw $open.Exception.GetBaseException() }
        if ($open -and $open.IsCanceled) { throw 'CANCELLED' }
        $output
    } finally {
        $Job.Complete = $true
        $Job.Shell.Dispose()
    }
}

function Stop-PtAction($Job) {
    if (-not $Job) { return }
    $Job.State.Cancelled = $true
    if ($Job.State.CancelOpen) {
        # Cancel a queued invocation only. A running one belongs to the modal
        # UI and can finish when the user resolves it. Never wait for it here.
        if (-not $Job.Complete) { $Job.State.CancelOpen.Cancel() }
        $Job.State.CancelOpen.Dispose()
    }
    if ($Job.Complete) { return }
    if ($Job.Async.IsCompleted) { $Job.Shell.Dispose() }
    else { $null = $Job.Shell.BeginStop($null, $null) }
}
