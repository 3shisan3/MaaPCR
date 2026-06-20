$Root = Split-Path -Parent $PSScriptRoot

git -C $Root submodule update --init --recursive
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Host "Submodules initialized."
