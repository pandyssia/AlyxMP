# Creates devtools\luatest\.venv on first use (lupa + pytest), then runs the fake-engine tests.
# Usage: devtools\luatest\run.ps1 [pytest args]      Exit code is nonzero when a test fails.
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$py = Join-Path $here '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
    python -m venv (Join-Path $here '.venv')
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $py -m pip install --disable-pip-version-check -q lupa pytest
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
& $py -I (Join-Path $here 'run_tests.py') @args
exit $LASTEXITCODE
