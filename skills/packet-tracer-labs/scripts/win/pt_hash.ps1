# pt_hash.ps1 - size and SHA256 of a file on the Windows side.
# xfer.sh compares this against the Mac's shasum; a transfer is only done when
# the two match, never because scp exited 0 (it also exits 0 into the wrong dir).
#
# Output: SIZE=<n> SHA256=<lowercase hex>   or ERR=NOFILE
param([Parameter(Mandatory = $true)][string]$Path)
if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { "ERR=NOFILE PATH=$Path"; exit 1 }
$fi = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
$sha = (Get-FileHash -LiteralPath $fi.FullName -Algorithm SHA256 -ErrorAction Stop).Hash
"SIZE=$($fi.Length)"
"SHA256=$($sha.ToLowerInvariant())"
exit 0
