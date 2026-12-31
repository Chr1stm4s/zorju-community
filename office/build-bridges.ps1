param([switch]$Package)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
  $framework="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319"
  $csc="$framework\csc.exe"
  $toolDir=if($Package){'build\isolated'}else{'build'}
  New-Item -ItemType Directory -Path $toolDir -Force | Out-Null
  foreach($tool in 'SumPad','DraftPad'){
    $define=if($tool -eq 'SumPad'){'/define:CALC'}else{'/define:NOTE'}
    & $csc /nologo /optimize+ /target:winexe /platform:x64 /codepage:65001 $define "/out:$toolDir\$tool.exe" /r:System.Windows.Forms.dll /r:System.Drawing.dll DeskTool.cs
    if($LASTEXITCODE){throw 'Desktop tools build failed'}
    if($Package){
      try{ Copy-Item -LiteralPath "$toolDir\$tool.exe" -Destination "build\$tool.exe" -Force }
      catch [System.IO.IOException]{Write-Warning "Development $tool is running, packaged the fresh build separately."}
    }
  }
  $cache=Join-Path $PSScriptRoot 'build\nu85'
  New-Item -ItemType Directory -Force -Path $cache|Out-Null
  $pkg=Join-Path $cache 'microsoft.net.compilers.toolset.zip'
  if(!(Test-Path -LiteralPath $pkg)){Invoke-WebRequest -Uri 'https://api.nuget.org/v3-flatcontainer/microsoft.net.compilers.toolset/4.14.0/microsoft.net.compilers.toolset.4.14.0.nupkg' -OutFile $pkg}
  if((Get-FileHash -LiteralPath $pkg).Hash -ne '941a9cf3ea618d88d01a3dd6b1a45a06bcf07716a9f81ce4031caa3edd24a845'){throw 'Unexpected Roslyn release'}
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $archive=[IO.Compression.ZipFile]::OpenRead($pkg)
  try{
    $refs=@()
    foreach($name in 'Microsoft.CodeAnalysis','Microsoft.CodeAnalysis.CSharp','Microsoft.CodeAnalysis.VisualBasic','System.Collections.Immutable','System.Reflection.Metadata','System.Memory'){
      $out=Join-Path $cache "$name.dll"
      [IO.Compression.ZipFileExtensions]::ExtractToFile($archive.GetEntry("tasks/net472/$name.dll"),$out,$true)
      $refs+="/r:$out"
    }
  }finally{$archive.Dispose()}
  & $csc /nologo /optimize+ /target:exe /platform:x64 /out:build\CompilerBridge.exe "/r:$framework\netstandard.dll" @refs CompilerBridge.cs
  if($LASTEXITCODE){throw 'Compiler bridge build failed'}
  & $csc /nologo /optimize+ /target:exe /platform:x64 /out:build\ManagedRunner.exe ManagedRunner.cs
  if($LASTEXITCODE){throw 'Managed runtime build failed'}
  & $csc /nologo /optimize+ /target:exe /platform:x64 /out:build\WindowBridge.exe "/r:$framework\WPF\UIAutomationClient.dll" "/r:$framework\WPF\UIAutomationTypes.dll" "/r:$framework\WPF\WindowsBase.dll" /r:System.Drawing.dll /r:System.Web.Extensions.dll /r:Microsoft.CSharp.dll WindowBridge.cs WindowPixels.cs DesktopInput.cs OfficeInput.cs FileDialog.cs
  if($LASTEXITCODE){throw 'Window automation build failed'}
}finally{Pop-Location}
