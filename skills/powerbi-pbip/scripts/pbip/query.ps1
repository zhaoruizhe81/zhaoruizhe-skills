# 只查询本次打开的 Desktop 子进程，避免读到用户已打开的其他模型。
function Invoke-ModelQueries([int]$desktopId, [string]$directory) {
    $version = (Get-Item -LiteralPath $exe).VersionInfo.FileVersion
    Set-Content -LiteralPath (Join-Path $directory 'desktop-version.txt') -Value $version -Encoding utf8
    $port = Wait-DesktopState '本地模型端口' {
        $engines = @(Get-CimInstance Win32_Process -Filter "Name='msmdsrv.exe' AND ParentProcessId=$desktopId")
        if ($engines.Count -gt 1) { throw 'Desktop 子进程中存在多个模型' }
        if (!$engines.Count) { return }
        $ports = @(Get-NetTCPConnection -State Listen -OwningProcess $engines[0].ProcessId -ErrorAction SilentlyContinue |
            Where-Object LocalAddress -in '127.0.0.1','::1' | Select-Object -ExpandProperty LocalPort -Unique)
        if ($ports.Count -gt 1) { throw '本地模型监听端口不唯一' }
        if ($ports.Count) { return $ports[0] }
    } 30
    $dll = Join-Path (Split-Path $exe) 'Microsoft.PowerBI.AdomdClient.dll'
    $null = [Reflection.Assembly]::LoadFrom($dll)
    $connection = [Microsoft.AnalysisServices.AdomdClient.AdomdConnection]::new("Data Source=localhost:$port;Connect Timeout=15")
    try {
        $connection.Open()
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
