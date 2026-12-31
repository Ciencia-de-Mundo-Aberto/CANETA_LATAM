$env:CANETA_REF = $env:ALVO
$env:Path = (($env:Path -split ';') | Where-Object { $_ -and $_ -notmatch 'git|mingw|usr\\bin|uv|python|hostedtoolcache|\.local|Strawberry' }) -join ';'
$env:UV_PYTHON_PREFERENCE = "only-managed"
"git: $((Get-Command git -ErrorAction SilentlyContinue).Source) uv: $((Get-Command uv -ErrorAction SilentlyContinue).Source)"
Remove-Item Env:PSModulePath  # o do PowerShell 7 atrapalha o 5.1, que é o do clique duplo
New-Item -ItemType Directory C:\e -Force | Out-Null
Copy-Item install.ps1, packaging\install.bat C:\e
$p = Start-Process cmd -ArgumentList '/c C:\e\install.bat > C:\e\log.txt 2>&1' -PassThru
$ok = $false
foreach ($i in 1..100) { Start-Sleep 3; if (Get-Process caneta -ErrorAction SilentlyContinue) { $ok = $true; break }; if ($p.HasExited) { break } }
Start-Sleep 6
Get-Content C:\e\log.txt | ForEach-Object { $_ -replace 'auth\?t=\S+', 'auth' } | Select-Object -Last 14
$v = & "$HOME\.local\bin\caneta.exe" --version
"$v | abriu: $ok | atalho: $(Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\CANETA.lnk")"
Stop-Process -Name caneta -Force -ErrorAction SilentlyContinue
if (-not $ok -or $v -ne 'caneta 0.1.12') { exit 1 }
exit 0
