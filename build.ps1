$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    python -X utf8 scripts/speech.py
    if ($LASTEXITCODE) { throw 'Speech resource verification failed' }
    python -m pip download --only-binary=:all: --no-deps --require-hashes -r scripts/packages.txt -d office/bundled
    if ($LASTEXITCODE) { throw 'Package verification failed' }
    & ./office/build-runtime.ps1
    if ($LASTEXITCODE) { throw 'Runtime build failed' }
    dotnet publish desktop/Zorju.csproj -c Release -o dist
    if ($LASTEXITCODE) { throw 'Windows application build failed' }
    Copy-Item -LiteralPath office/build/dist/OfficeRuntime.exe -Destination dist/OfficeRuntime.exe -Force
    Copy-Item -LiteralPath LICENSE,THIRD_PARTY.md,office/ui/Anuphan-OFL.txt,office/ui/Three-LICENSE.txt -Destination dist -Force
    Write-Host 'Ready to run dist/Zorju.exe'
} finally { Pop-Location }
