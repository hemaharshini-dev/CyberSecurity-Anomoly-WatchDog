[CmdletBinding()]
param(
    [ValidateSet('status','setup','account','start','kafka','resume','verify','check','benchmark','live-benchmark','kafka-check','shell','smoke')]
    [string]$Action = 'status',
    [string]$Run
)
$ErrorActionPreference = 'Stop'
$distribution = 'Ubuntu-22.04'
if ($Action -eq 'status') {
    wsl.exe --list --verbose
    exit $LASTEXITCODE
}
$parameters = @('--distribution', $distribution, '--cd', $PSScriptRoot, '--exec', '/bin/bash', './scripts/wsl-run.sh', $Action)
if ($Action -eq 'resume') {
    if ($Run -notmatch '^(simulation/)?live-[a-zA-Z0-9_-]+$') {
        throw 'Supply the live run name printed at startup, for example live-12345678.'
    }
    $parameters += "simulation/$(Split-Path -Leaf $Run)"
} elseif ($Run) {
    throw 'Only resume takes a run name.'
}
wsl.exe @parameters
exit $LASTEXITCODE
