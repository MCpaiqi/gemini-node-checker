$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

$Python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
$OutDir = if ($env:OUT_DIR) { $env:OUT_DIR } else { "release" }

if (Test-Path "build/pyinstaller") {
    Remove-Item -Recurse -Force "build/pyinstaller"
}
if (Test-Path "build/GeminiNodeChecker.spec") {
    Remove-Item -Force "build/GeminiNodeChecker.spec"
}
if (Test-Path $OutDir) {
    Remove-Item -Recurse -Force $OutDir
}
New-Item -ItemType Directory -Path "build/pyinstaller", $OutDir -Force | Out-Null

$IconIco = Join-Path $RootDir "assets\icon.ico"
$IconPng = Join-Path $RootDir "assets\icon.png"

& $Python -m PyInstaller `
    --noconfirm --clean --onefile --windowed `
    --name GeminiNodeChecker `
    --icon $IconIco `
    --add-data "$IconPng;assets" `
    --distpath $OutDir `
    --workpath build/pyinstaller `
    --specpath build `
    run_gui.pyw

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed with exit code $LASTEXITCODE"
}

$ExePath = Join-Path $OutDir "GeminiNodeChecker.exe"
$ZipPath = Join-Path $OutDir "GeminiNodeChecker-windows-x64.zip"

Compress-Archive -Path $ExePath -DestinationPath $ZipPath -Force

$ShaLines = @(
    $ExePath,
    $ZipPath
) | ForEach-Object {
    $hash = (Get-FileHash -Path $_ -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $(Split-Path -Leaf $_)"
}

$ShaPath = Join-Path $OutDir "SHA256SUMS.txt"
Set-Content -Path $ShaPath -Value $ShaLines -Encoding ascii

Write-Output "Created $ExePath"
Write-Output "Created $ZipPath"
Write-Output "Created $ShaPath"
Get-Content $ShaPath
