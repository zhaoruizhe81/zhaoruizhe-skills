# pt_uia.ps1 - dump the UI Automation subtree of a Packet Tracer window.
# PT's dialogs are Qt, not Win32, so whether they can be driven without screen
# coordinates depends on what they expose here. Run this when a new dialog
# appears and you need stable control ids instead of guessed (x, y).
#
# Output: one line per element, "DEPTH|TYPE|NAME|AUTOID|ENABLED|FOCUSED|x,y,w,h"
param(
    [string]$Like = '*',   # window title filter, e.g. 'Open*' or 'Router5'
    [int]$Depth = 5,
    [int]$Max = 120
)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

$AE = [System.Windows.Automation.AutomationElement]
$scope = [System.Windows.Automation.TreeScope]
$ptPids = @(Get-Process PacketTracer -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
if ($ptPids.Count -eq 0) { "ERR=NOPT"; exit 1 }

$script:n = 0
function Walk($el, $d) {
    if ($script:n -ge $Max -or $d -gt $Depth) { return }
    $script:n++
    $c = $el.Current
    $r = $c.BoundingRectangle
    $name = $c.Name -replace '[\r\n|]', ' '
    if ($name.Length -gt 60) { $name = $name.Substring(0, 60) }
    "{0}|{1}|{2}|{3}|{4}|{5}|{6},{7},{8},{9}" -f $d, $c.ControlType.ProgrammaticName.Replace('ControlType.', ''),
        $name, $c.AutomationId, $c.IsEnabled, $c.HasKeyboardFocus,
        [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height
    $kids = $el.FindAll($scope::Children, [System.Windows.Automation.Condition]::TrueCondition)
    foreach ($k in $kids) { Walk $k ($d + 1) }
}

$tops = $AE::RootElement.FindAll($scope::Children, [System.Windows.Automation.Condition]::TrueCondition)
$hit = 0
foreach ($t in $tops) {
    if ($ptPids -notcontains $t.Current.ProcessId) { continue }
    if ($t.Current.Name -notlike $Like) { continue }
    $hit++
    Walk $t 0
}
if ($hit -eq 0) { "ERR=NOWINDOW matching '$Like'" }
