$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
  & "$PSScriptRoot/build-bridges.ps1" -Package
  $py='build/env/Scripts/python.exe'
  if(!(Test-Path $py)){python -m venv build/env; & $py -m pip install -r requirements-win.txt}
  & $py -c "import quickjs, playwright.sync_api, greenlet, zxingcpp, PIL.Image, pydantic_monty, lupa.lua54, yaml, pefile, pypdf"
  if($LASTEXITCODE){ & $py -m pip install -r requirements-win.txt; if($LASTEXITCODE){throw 'Office dependencies failed'} }
  & $py -m pip check
  if($LASTEXITCODE){throw 'Office dependencies incomplete'}
  # Compile separately while a live skills check may still have the development host open.
  $staging=Join-Path $PSScriptRoot 'build/isolated'
  New-Item -ItemType Directory -Path $staging -Force | Out-Null
  $compiled=Join-Path $staging 'PortableHost.exe'
  & "$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe" /nologo /optimize+ /target:exe /platform:x64 "/out:$compiled" /r:System.IO.Compression.dll PortableHost.cs
  if($LASTEXITCODE){throw 'Isolated worker host failed'}
  $devHost=Join-Path $PSScriptRoot 'build/PortableHost.exe'
  $stopAt=[DateTime]::UtcNow.AddSeconds(20)
  do {
    try {
      if(Test-Path -LiteralPath $devHost){[IO.File]::Replace($compiled,$devHost,[NullString]::Value)}
      else{[IO.File]::Move($compiled,$devHost)}
      break
    } catch [System.IO.IOException] {
      if([DateTime]::UtcNow -ge $stopAt){throw}
      Start-Sleep -Milliseconds 200
    }
  } while($true)
  & $py -m PyInstaller --noconfirm --log-level WARN --onefile --name OfficeRuntime --distpath build/dist --workpath build/objects --specpath build --add-data "$PSScriptRoot/speech-assets.json;." --add-data "$PSScriptRoot/thai_local.py;." --add-data "$PSScriptRoot/bundled;bundled" --hidden-import fractions --hidden-import xml.sax.saxutils --hidden-import encodings.shift_jis --hidden-import encodings.cp874 --hidden-import encodings.tis_620 --add-binary "$PSScriptRoot/build/CompilerBridge.exe;isolated" --add-binary "$PSScriptRoot/build/ManagedRunner.exe;isolated" --add-binary "$PSScriptRoot/build/WindowBridge.exe;isolated" --add-binary "$PSScriptRoot/build/isolated/SumPad.exe;isolated" --add-binary "$PSScriptRoot/build/isolated/DraftPad.exe;isolated" --add-binary "$PSScriptRoot/build/PortableHost.exe;isolated" --add-binary "$PSScriptRoot/build/env/Scripts/monty.exe;isolated" --hidden-import pydantic_monty._binary --copy-metadata pydantic-monty --copy-metadata pydantic-monty-runtime --copy-metadata pydantic-monty-client --copy-metadata typing-extensions --copy-metadata lupa --copy-metadata PyYAML --copy-metadata quickjs-ng --copy-metadata playwright --copy-metadata greenlet --copy-metadata zxing-cpp --copy-metadata pillow --add-binary "$PSScriptRoot/build/env/Lib/site-packages/zxing_cpp.libs/*.dll;zxing_cpp.libs" --collect-all sherpa_onnx --collect-all _sounddevice_data engine.py
  if($LASTEXITCODE){throw 'Office build failed'}
} finally {Pop-Location}
