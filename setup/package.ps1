$ErrorActionPreference='Stop'
Push-Location "$PSScriptRoot/.."
try {
    & office/build/env/Scripts/python.exe -X utf8 scripts/notices.py
    if ($LASTEXITCODE) { throw 'Could not collect dependency notices' }
    $compiler="$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    $common=@('/nologo','/target:winexe','/platform:x64','/codepage:65001','/optimize+',
        '/r:System.Drawing.dll','/r:System.Windows.Forms.dll','/r:Microsoft.CSharp.dll',
        '/resource:setup\office.png,office','setup\Install.cs','setup\Setup.cs')
    & $compiler /define:REMOVE /out:dist\Remove.exe @common
    if ($LASTEXITCODE) { throw 'Uninstaller compile failed' }
    $payload='Zorju.exe','OfficeRuntime.exe','LICENSE','Three-LICENSE.txt','Anuphan-OFL.txt','THIRD_PARTY.md','Notices.txt','Remove.exe'
    $payload | ForEach-Object { (Get-FileHash -LiteralPath "dist\$_").Hash } | Set-Content -Encoding ascii dist\hashes
    $resources=$payload | ForEach-Object { "/resource:dist\$_,$_" }
    & $compiler /out:dist\ZorjuSetup.exe @resources /resource:dist\hashes,hashes @common
    if ($LASTEXITCODE) { throw 'Installer compile failed' }
    (Get-FileHash -LiteralPath 'dist\ZorjuSetup.exe').Hash.ToLowerInvariant()+'  ZorjuSetup.exe' | Set-Content -Encoding ascii dist\SHA256SUMS.txt
    Get-Content dist\SHA256SUMS.txt
} finally { Pop-Location }
