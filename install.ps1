# Installs Echodive inside this folder only (.venv).
#   powershell -ExecutionPolicy Bypass -File install.ps1        what you need to use it
#   powershell -ExecutionPolicy Bypass -File install.ps1 dev    with the test tools
param([string]$what = "")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$target = if ($what) { ".[$what]" } else { "." }

function Test-Python($command, $more) {
    # The "python" of a new PC only opens the Store, so ask it for its version first.
    try { & $command @more -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>$null; return $LASTEXITCODE -eq 0 }
    catch { return $false }
}

if (-not (Test-Path ".venv")) {
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv venv --seed --python 3.12 .venv
    } else {
        $ways = @(@("py", "-3.13"), @("py", "-3.12"), @("py", "-3.11"), @("python"), @("python3"))
        $way = $ways | Where-Object { Test-Python $_[0] @($_ | Select-Object -Skip 1) } | Select-Object -First 1
        if (-not $way) {
            Write-Host "Python 3.11 or later is needed. This installs it:  winget install Python.Python.3.12"
            Write-Host "Then close this window, open a new one and start again."
            exit 1
        }
        & $way[0] @($way | Select-Object -Skip 1) -m venv .venv
    }
}
& ".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -e $target
if ($LASTEXITCODE -ne 0) { exit 1 }
Write-Host ""
Write-Host "Installed. Test it now:  .venv\Scripts\echodive check"
