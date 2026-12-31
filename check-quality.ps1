# cxquality pipes our browser ES modules to node --check via stdin.
param([switch]$Staged)

$previousOptions = $env:NODE_OPTIONS
Push-Location $PSScriptRoot
try {
    $env:NODE_OPTIONS = "$previousOptions --input-type=module".Trim()
    if ($Staged) {
        cxquality --staged
    } else {
        cxquality
    }
    $code = $LASTEXITCODE
} finally {
    $env:NODE_OPTIONS = $previousOptions
    Pop-Location
}
exit $code
