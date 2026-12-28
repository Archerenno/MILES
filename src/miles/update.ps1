# Updates MILES and opens it again. Started by miles.update, in its own window.
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][int]$MilesProcess,
    [switch]$Minimised
)

$Host.UI.RawUI.WindowTitle = 'Updating MILES'
Set-Location -LiteralPath $Root

# Setup can't replace packages that a running MILES has open.
Wait-Process -Id $MilesProcess -Timeout 30 -ErrorAction SilentlyContinue

$steps = @(
    @('git', 'pull', '--ff-only', 'origin', 'main'),
    @('npm.cmd', 'run', 'setup'),
    @('npm.cmd', 'run', 'build')
)
foreach ($step in $steps) {
    $program, $arguments = $step
    Write-Host "`n> $step" -ForegroundColor Green
    $global:LASTEXITCODE = 1  # In case the program can't be started at all.
    & $program @arguments
    if ($LASTEXITCODE -ne 0) {
        Write-Host "`nThe update stopped at: $step" -ForegroundColor Red
        Write-Host 'The error is above. Once it is fixed, start MILES and choose Yes again.'
        Read-Host 'Press Enter to close this window'
        exit 1
    }
}

$start = @('-m', 'miles.windowed')
if ($Minimised) { $start += '--minimised' }
Start-Process -FilePath (Join-Path $Root '.venv\Scripts\pythonw.exe') -ArgumentList $start -WorkingDirectory $Root
