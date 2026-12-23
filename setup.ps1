# Bring a standards publisher to this template's shape: setup.ps1 PUBLISHER [--select PLUGIN]...
$ErrorActionPreference = 'Stop'
uv run --quiet --locked --project $PSScriptRoot setup-publisher --template $PSScriptRoot @args
exit $LASTEXITCODE
