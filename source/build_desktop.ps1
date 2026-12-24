param(
    [Parameter(Mandatory)] [string] $ElectronZip,
    [Parameter(Mandatory)] [string] $ElectronSHA256,
    [string] $Go = 'go',
    [string] $Python = 'python',
    [string] $Npm = 'npm.cmd',
    [ValidatePattern('^[a-fA-F0-9]{40}$')] [string] $SigningThumbprint,
    [ValidateSet('CurrentUser', 'LocalMachine')] [string] $SigningStore = 'CurrentUser',
    [string] $ArtifactSigningDlib,
    [string] $ArtifactSigningMetadata,
    [string] $SignTool,
    [string] $TimestampUrl
)

$ErrorActionPreference = 'Stop'
$ElectronZip = (Resolve-Path -LiteralPath $ElectronZip).Path
$desktop = Join-Path $PSScriptRoot 'desktop'
$manifest = Get-Content -LiteralPath (Join-Path $desktop 'package.json') -Raw | ConvertFrom-Json
$expectedZip = "electron-v$($manifest.devDependencies.electron)-win32-x64.zip"
if ((Split-Path -Leaf $ElectronZip) -ne $expectedZip) { throw "Use $expectedZip for this SkyTune build." }
if ((Get-FileHash -LiteralPath $ElectronZip -Algorithm SHA256).Hash -ne $ElectronSHA256) {
    throw 'Electron archive SHA-256 verification failed.'
}

$signingOptions = @()
if ($ArtifactSigningDlib -or $ArtifactSigningMetadata) {
    if ($SigningThumbprint -or !$ArtifactSigningDlib -or !$ArtifactSigningMetadata) {
        throw 'Provide either a certificate thumbprint or both Artifact Signing file paths.'
    }
    $signingOptions = @('/dlib', (Resolve-Path -LiteralPath $ArtifactSigningDlib).Path,
                        '/dmdf', (Resolve-Path -LiteralPath $ArtifactSigningMetadata).Path)
    if (!$TimestampUrl) { $TimestampUrl = 'http://timestamp.acs.microsoft.com' }
} elseif ($SigningThumbprint) {
    $certificate = Get-ChildItem -LiteralPath "Cert:\$SigningStore\My" -CodeSigningCert |
        Where-Object { $_.Thumbprint -eq $SigningThumbprint -and $_.HasPrivateKey -and
            $_.NotBefore -le (Get-Date) -and $_.NotAfter -gt (Get-Date) }
    if (!$certificate) { throw 'The specified code-signing certificate with a usable private key was not found.' }
    $signingOptions = @('/s', 'My', '/sha1', $SigningThumbprint)
    if ($SigningStore -eq 'LocalMachine') { $signingOptions += '/sm' }
    if (!$TimestampUrl) { $TimestampUrl = 'http://timestamp.digicert.com' }
}

if ($signingOptions.Count) {
    if ($SignTool) {
        $SignTool = (Resolve-Path -LiteralPath $SignTool).Path
    } else {
        $sdk = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin'
        $SignTool = (Get-Command signtool.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
        if (!$SignTool) {
            $SignTool = Get-ChildItem -LiteralPath $sdk -Directory -ErrorAction SilentlyContinue |
                Where-Object Name -Match '^\d+\.\d+\.\d+\.\d+$' |
                Sort-Object { [version] $_.Name } -Descending |
                ForEach-Object { Join-Path $_.FullName 'x64\signtool.exe' } |
                Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
        }
        if (!$SignTool) { throw 'Windows SignTool was not found. Specify -SignTool or install the Windows SDK.' }
    }
}

function Sign-ReleaseBinary([string] $Binary) {
    if (!$signingOptions.Count) { return }
    & $SignTool sign /fd SHA256 /tr $TimestampUrl /td SHA256 /d SkyTune @signingOptions $Binary
    if ($LASTEXITCODE -ne 0) { throw "Signing failed for $Binary." }
    & $SignTool verify /pa /all /tw $Binary
    if ($LASTEXITCODE -ne 0) { throw "Signature verification failed for $Binary." }
}

$forgeEnvironment = @{
    SKYTUNE_FORGE_OUT = $env:SKYTUNE_FORGE_OUT
    SKYTUNE_FORGE_ENGINE = $env:SKYTUNE_FORGE_ENGINE
    SKYTUNE_ELECTRON_ZIP_DIR = $env:SKYTUNE_ELECTRON_ZIP_DIR
}
Push-Location $PSScriptRoot
try {
    if (!(Test-Path -LiteralPath (Join-Path $desktop 'node_modules\.bin\electron-forge.cmd'))) {
        throw 'Install the locked Forge dependencies with npm --prefix desktop ci --ignore-scripts.'
    }
    & $Python -m PyInstaller --onefile --console --noupx --name Trimline --icon assets\app.ico --noconfirm trimline_engine.py
    if ($LASTEXITCODE -ne 0) { throw 'Trimline Engine build failed.' }
    $dist = (Resolve-Path -LiteralPath dist).Path
    $stage = Join-Path $dist ('forge-' + [guid]::NewGuid().ToString('N'))
    $env:SKYTUNE_FORGE_ENGINE = Join-Path $stage 'trimline'
    $env:SKYTUNE_FORGE_OUT = Join-Path $stage 'desktop'
    $env:SKYTUNE_ELECTRON_ZIP_DIR = Split-Path -Parent $ElectronZip
    $null = New-Item -ItemType Directory -Path $env:SKYTUNE_FORGE_ENGINE
    foreach ($name in 'Trimline.exe') {
        $binary = Join-Path $env:SKYTUNE_FORGE_ENGINE $name
        Copy-Item -LiteralPath (Join-Path $dist $name) -Destination $binary
        Sign-ReleaseBinary $binary
    }

    & $Npm --prefix $desktop run package -- --platform=win32 --arch=x64
    if ($LASTEXITCODE -ne 0) { throw 'Electron Forge packaging failed.' }
    $app = Join-Path $env:SKYTUNE_FORGE_OUT 'SkyTune-win32-x64'
    $capture = Join-Path $PSScriptRoot 'vendor\skytune-capture'
    $verifyCapture = @'
from hashlib import file_digest
from trimline_presentmon import SHA256, HOOK_SHA256, bundled_executable, bundled_hook
ok = lambda p, h: file_digest(p.open("rb"), "sha256").hexdigest() == h
raise SystemExit(not (ok(bundled_executable(), SHA256) and ok(bundled_hook(), HOOK_SHA256)))
'@
    $verifyCapture | & $Python -
    if ($LASTEXITCODE -ne 0) { throw 'The bundled SkyTune Capture binaries could not be verified.' }
    $captureTarget = New-Item -ItemType Directory -Path (Join-Path $app 'resources\capture')
    Copy-Item -LiteralPath (Join-Path $capture 'SkyTunePresentMon.exe'), (Join-Path $capture 'SkyTuneHook.dll') -Destination $captureTarget.FullName
    Sign-ReleaseBinary (Join-Path $app 'SkyTune.exe')
    $uninstaller = Join-Path $app 'SkyTuneUninstall.exe'
    $icon = Join-Path $PSScriptRoot 'assets\app.ico'
    Push-Location wizard
    try {
        $captureHelper = Join-Path $captureTarget.FullName 'SkyTuneCapture.exe'
        & $Go build -buildvcs=false -trimpath -ldflags '-s -w -H=windowsgui' -o $captureHelper ./cmd/capture
        if ($LASTEXITCODE -ne 0) { throw 'SkyTune recording helper build failed.' }
        & $Go build -buildvcs=false -trimpath -ldflags '-s -w -H=windowsgui' -o $uninstaller ./cmd/uninstall
        if ($LASTEXITCODE -ne 0) { throw 'SkyTune uninstaller build failed.' }
    } finally {
        Pop-Location
    }
    $uninstallMetadata = Join-Path $PSScriptRoot 'assets\uninstall_version_info.txt'
    & $Python -c 'import sys; from PyInstaller.utils.win32.icon import CopyIcons_FromIco; from PyInstaller.utils.win32 import versioninfo; CopyIcons_FromIco(sys.argv[1], [sys.argv[2]]); versioninfo.write_version_info_to_executable(sys.argv[1], versioninfo.load_version_info_from_text_file(sys.argv[3]))' $uninstaller $icon $uninstallMetadata
    if ($LASTEXITCODE -ne 0) { throw 'Could not add the icon and version information to the uninstaller.' }
    Sign-ReleaseBinary $uninstaller
    $captureMetadata = Join-Path $PSScriptRoot 'assets\capture_version_info.txt'
    & $Python -c 'import sys; from PyInstaller.utils.win32.icon import CopyIcons_FromIco; from PyInstaller.utils.win32 import versioninfo; CopyIcons_FromIco(sys.argv[1], [sys.argv[2]]); versioninfo.write_version_info_to_executable(sys.argv[1], versioninfo.load_version_info_from_text_file(sys.argv[3]))' $captureHelper $icon $captureMetadata
    if ($LASTEXITCODE -ne 0) { throw 'Could not add recording helper metadata.' }
    Sign-ReleaseBinary $captureHelper
    & $Python package_desktop.py $app 'wizard\payload\SkyTune.zip'
    if ($LASTEXITCODE -ne 0) { throw 'Go installer payload packaging failed.' }

    $setup = Join-Path $stage 'SkyTuneSetup.exe'
    Push-Location wizard
    try {
        & $Go build -buildvcs=false -trimpath -ldflags '-s -w -H=windowsgui' -o $setup .
        if ($LASTEXITCODE -ne 0) { throw 'Go setup wizard build failed.' }
    } finally {
        Pop-Location
    }
    & $Python -c 'import sys; from PyInstaller.utils.win32.icon import CopyIcons_FromIco; CopyIcons_FromIco(sys.argv[1], [sys.argv[2]])' $setup $icon
    if ($LASTEXITCODE -ne 0) { throw 'Could not add the icon to the Go installer.' }
    $metadata = Join-Path $PSScriptRoot 'assets\setup_version_info.txt'
    & $Python -c 'import sys; from PyInstaller.utils.win32 import versioninfo; versioninfo.write_version_info_to_executable(sys.argv[1], versioninfo.load_version_info_from_text_file(sys.argv[2]))' $setup $metadata
    if ($LASTEXITCODE -ne 0) { throw 'Could not add Windows version information to the Go installer.' }
    Sign-ReleaseBinary $setup
    Move-Item -LiteralPath $setup -Destination (Join-Path $dist 'SkyTuneSetup.exe') -Force
    $status = if ($signingOptions.Count) { 'signed and verified' } else { 'unsigned' }
    Write-Output "Built dist\SkyTuneSetup.exe ($status)"
} finally {
    foreach ($entry in $forgeEnvironment.GetEnumerator()) {
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
    }
    Pop-Location
}
