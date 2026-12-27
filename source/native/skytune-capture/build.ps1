# Builds SkyTune Capture (SkyTuneHook.dll + SkyTunePresentMon.exe) with Zig's bundled clang/mingw.
# Usage: .\build.ps1 [-Zig <path to zig.exe>]
param([string]$Zig = 'zig')
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$out = Join-Path $here '..\..\vendor\skytune-capture'
New-Item -ItemType Directory -Force -Path $out | Out-Null
& $Zig cc -target x86_64-windows-gnu -O2 -shared -o (Join-Path $out 'SkyTuneHook.dll') (Join-Path $here 'hook.c') -ld3d11 -ldxgi -ld3d9 -luser32 -lgdi32 -lkernel32
if ($LASTEXITCODE -ne 0) { throw 'SkyTuneHook.dll build failed.' }
& $Zig cc -target x86_64-windows-gnu -O2 -municode -o (Join-Path $out 'SkyTunePresentMon.exe') (Join-Path $here 'injector.c') -lshell32 -luser32 -lkernel32 -ladvapi32
if ($LASTEXITCODE -ne 0) { throw 'SkyTunePresentMon.exe build failed.' }
Get-FileHash (Join-Path $out 'SkyTuneHook.dll'), (Join-Path $out 'SkyTunePresentMon.exe') -Algorithm SHA256 | Format-Table Hash, Path -AutoSize
