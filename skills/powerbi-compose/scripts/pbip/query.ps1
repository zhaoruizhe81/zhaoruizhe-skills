# 只查询本次打开的 Desktop 子进程，避免读到用户已打开的其他模型。
function Find-LocalModel([int]$desktopId) {
    Wait-DesktopState '本地模型端口' {
        $engines = @(Get-CimInstance Win32_Process -Filter "Name='msmdsrv.exe' AND ParentProcessId=$desktopId")
        if ($engines.Count -gt 1) { throw 'Desktop 子进程中存在多个模型' }
        if (!$engines.Count) { return }
        $ports = @(Get-NetTCPConnection -State Listen -OwningProcess $engines[0].ProcessId -ErrorAction SilentlyContinue |
            Where-Object LocalAddress -in '127.0.0.1','::1' | Select-Object -ExpandProperty LocalPort -Unique)
        if ($ports.Count -gt 1) { throw '本地模型监听端口不唯一' }
        if ($ports.Count) { return @{port=$ports[0]; enginePid=$engines[0].ProcessId; desktopPid=$desktopId} }
    } 30
}

function Read-LocalModel([int]$desktopId, [string]$destination) {
    $info = Find-LocalModel $desktopId
    $bin = Split-Path $exe
    foreach ($lib in 'Core','Tabular') {
        $null = [Reflection.Assembly]::LoadFrom((Join-Path $bin "Microsoft.AnalysisServices.Server.$lib.dll"))
    }
    $server = [Microsoft.AnalysisServices.Tabular.Server]::new()
    try {
        $server.Connect("localhost:$($info.port)")
        $model = Wait-DesktopState '模型就绪' {
            if ($server.Databases.Count -eq 1 -and $server.Databases[0].Model.Tables.Count) { return $server.Databases[0].Model }
            $server.Refresh()
        } 25
        $info.file = $item.FullName
        $info.desktopVersion = (Get-Item -LiteralPath $exe).VersionInfo.FileVersion
        $info.tables = @(foreach ($t in $model.Tables) {
            $partitions = @(foreach ($p in $t.Partitions) {
                @{name=$p.Name;state=$p.State.ToString();error=$p.ErrorMessage}
            })
            $issues = @(foreach ($o in @($t.Columns)+@($t.Measures)) {
                if ($o.ErrorMessage) { @{name=$o.Name;kind=$o.GetType().Name;error=$o.ErrorMessage} }
            })
            @{name=$t.Name; partitions=$partitions; errors=$issues}
        })
        $info.relationships = @(foreach ($r in $model.Relationships) {
            @{name=$r.Name;from="$($r.FromTable.Name)[$($r.FromColumn.Name)]";to="$($r.ToTable.Name)[$($r.ToColumn.Name)]";active=$r.IsActive}
        })
        $info | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $destination -Encoding utf8
    } finally { $server.Disconnect(); $server.Dispose() }
}

function Invoke-ModelQueries([int]$desktopId, [string]$directory) {
    $version = (Get-Item -LiteralPath $exe).VersionInfo.FileVersion
    Set-Content -LiteralPath (Join-Path $directory 'desktop-version.txt') -Value $version -Encoding utf8
    $port = (Find-LocalModel $desktopId).port
    $dll = Join-Path (Split-Path $exe) 'Microsoft.PowerBI.AdomdClient.dll'
    $null = [Reflection.Assembly]::LoadFrom($dll)
    $connection = [Microsoft.AnalysisServices.AdomdClient.AdomdConnection]::new("Data Source=localhost:$port;Connect Timeout=15")
    try {
        $null = Wait-DesktopState '模型可查询' {
            try {
                if ($connection.State -ne 'Open') { $connection.Open() }
                $ping = $connection.CreateCommand()
                try {
                    $ping.CommandText = 'EVALUATE ROW("Ready",1)'
                    $ping.CommandTimeout = 5
                    $ping.ExecuteReader().Dispose()
                    return $true
                } finally { $ping.Dispose() }
            } catch { $connection.Close(); return $false }
        } 35
        $queries = Get-Content -Raw -LiteralPath (Join-Path $directory 'queries.json') | ConvertFrom-Json -NoEnumerate
        $results = foreach ($entry in $queries) {
            $command = $connection.CreateCommand()
            try {
                $command.CommandText = $entry.dax
                $command.CommandTimeout = 45
                $reader = $command.ExecuteReader()
                try {
                    $columns = @(for ($i=0; $i -lt $reader.FieldCount; $i++) {
                        $reader.GetName($i) -replace '^\[(.+)\]$', '$1'
                    })
                    $rows = @(while ($reader.Read()) {
                        $row = [ordered]@{}
                        for ($i=0; $i -lt $reader.FieldCount; $i++) {
                            $name = $columns[$i]
                            if ($row.Contains($name)) { throw "结果列重名 $name" }
                            $row[$name] = if ($reader.IsDBNull($i)) { $null } else { $reader.GetValue($i) }
                        }
                        $row
                    })
                    if ($reader.NextResult()) { throw '每项仅支持一个结果集' }
                    @{name=$entry.name; columns=$columns; rows=$rows}
                } finally { $reader.Dispose() }
            } catch {
                # 不把数据提供程序的原始异常（可能包含连接参数）写进报告。
                @{name=$entry.name; failed=$true}
            }
            finally { $command.Dispose() }
        }
        ConvertTo-Json -InputObject @($results) -Depth 8 -Compress |
            Set-Content -LiteralPath (Join-Path $directory 'results.json') -Encoding utf8
    } finally { $connection.Dispose() }
}
