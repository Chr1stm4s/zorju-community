param([switch]$Installer)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (!$Installer) {
        python -X utf8 scripts/speech.py
        if ($LASTEXITCODE) { throw 'Speech resource verification failed' }
    }
    python -m pip download --only-binary=:all: --no-deps --require-hashes -r scripts/packages.txt -d office/bundled
    if ($LASTEXITCODE) { throw 'Package verification failed' }
    & ./office/build-runtime.ps1
    if ($LASTEXITCODE) { throw 'Runtime build failed' }
    dotnet publish desktop/Zorju.csproj -c Release -o dist
    if ($LASTEXITCODE) { throw 'Windows application build failed' }
    Copy-Item -LiteralPath office/build/dist/OfficeRuntime.exe -Destination dist/OfficeRuntime.exe -Force
    Copy-Item -LiteralPath LICENSE,THIRD_PARTY.md,office/ui/Anuphan-OFL.txt,office/ui/Three-LICENSE.txt -Destination dist -Force
    if ($Installer) { & ./setup/package.ps1 }
    else {
        New-Item -ItemType Directory -Force dist/models | Out-Null
        foreach ($name in (Get-Content office/speech-assets.json -Raw | ConvertFrom-Json).PSObject.Properties.Name) {
            Copy-Item -LiteralPath "office/models/$name" -Destination dist/models -Force
        }
        Write-Host 'Ready to run dist/Zorju.exe'
    }
} finally { Pop-Location }
