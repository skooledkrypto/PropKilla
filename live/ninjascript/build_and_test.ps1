# PropKilla - build and run the C# core tests, and (optionally) compile-check the NinjaScript files.
#
#   powershell -ExecutionPolicy Bypass -File live\ninjascript\build_and_test.ps1
#   powershell -ExecutionPolicy Bypass -File live\ninjascript\build_and_test.ps1 -CheckNinjaScript
#
# Nothing is installed and nothing outside this folder is written. NinjaTrader's DLLs are only read.
param([switch]$CheckNinjaScript)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$bin = Join-Path $here "Tests\bin"
New-Item -ItemType Directory -Force $bin | Out-Null

$fw = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319"
$fwCsc = Join-Path $fw "csc.exe"
if (-not (Test-Path $fwCsc)) { Write-Host "BLOCKED: .NET Framework compiler not found at $fwCsc"; exit 2 }

# 1. core + tests, with the compiler that ships with Windows (C# 5: the core is written to that level)
$core = Get-ChildItem (Join-Path $here "Core") -Filter *.cs | ForEach-Object { $_.FullName }
$tests = Get-ChildItem (Join-Path $here "Tests") -Filter *.cs | ForEach-Object { $_.FullName }
$exe = Join-Path $bin "PkTests.exe"
& $fwCsc /nologo /warnaserror+ /debug- /out:$exe /r:System.dll $core $tests
if ($LASTEXITCODE -ne 0) { Write-Host "CORE BUILD FAILED"; exit 1 }
& $exe
$testExit = $LASTEXITCODE
if ($testExit -ne 0) { Write-Host "CORE TESTS FAILED"; exit 1 }

if (-not $CheckNinjaScript) { exit 0 }

# 2. compile-check the NinjaScript strategy files against the installed NinjaTrader assemblies
$roslyn = Get-ChildItem "${env:ProgramFiles(x86)}\Microsoft Visual Studio", "$env:ProgramFiles\Microsoft Visual Studio" -Recurse -Filter csc.exe -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -like "*Roslyn*" } | Select-Object -First 1
$ntBin = Join-Path $env:ProgramFiles "NinjaTrader 8\bin"
$custom = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "NinjaTrader 8\bin\Custom"
if (-not $roslyn) { Write-Host "SKIPPED NinjaScript check: no Roslyn csc.exe (Visual Studio Build Tools) found. Compile inside NinjaTrader instead."; exit 0 }
if (-not (Test-Path (Join-Path $ntBin "NinjaTrader.Core.dll"))) { Write-Host "SKIPPED NinjaScript check: NinjaTrader 8 is not installed."; exit 0 }
if (-not (Test-Path (Join-Path $custom "NinjaTrader.Custom.dll"))) { Write-Host "SKIPPED NinjaScript check: NinjaTrader.Custom.dll not found (start NinjaTrader once)."; exit 0 }

$wpf = Join-Path $fw "WPF"
$refs = @(
    (Join-Path $fw "mscorlib.dll"), (Join-Path $fw "System.dll"), (Join-Path $fw "System.Core.dll"),
    (Join-Path $fw "System.Xml.dll"), (Join-Path $fw "System.Xaml.dll"), (Join-Path $fw "System.ComponentModel.DataAnnotations.dll"),
    (Join-Path $fw "System.Windows.Forms.dll"), (Join-Path $fw "System.Drawing.dll"), (Join-Path $fw "System.Xml.Linq.dll"),
    (Join-Path $fw "System.Data.dll"), (Join-Path $fw "Microsoft.CSharp.dll"), (Join-Path $fw "netstandard.dll"),
    (Join-Path $wpf "WindowsBase.dll"), (Join-Path $wpf "PresentationCore.dll"), (Join-Path $wpf "PresentationFramework.dll"),
    (Join-Path $ntBin "NinjaTrader.Core.dll"), (Join-Path $ntBin "NinjaTrader.Gui.dll"),
    (Join-Path $custom "NinjaTrader.Custom.dll"), (Join-Path $custom "NinjaTrader.Vendor.dll")
) | Where-Object { Test-Path $_ } | ForEach-Object { "/r:$_" }
$extra = Get-ChildItem $ntBin -Filter "SharpDX*.dll" -ErrorAction SilentlyContinue | ForEach-Object { "/r:$($_.FullName)" }
$strat = Get-ChildItem (Join-Path $here "Strategies") -Filter *.cs | ForEach-Object { $_.FullName }
$out = Join-Path $bin "PropKilla.NinjaScriptCheck.dll"
& $roslyn.FullName /nologo /noconfig /nostdlib+ /langversion:7.3 /target:library /nowarn:1591,1701,1702 /out:$out $refs $extra $core $strat
if ($LASTEXITCODE -ne 0) { Write-Host "NINJASCRIPT COMPILE CHECK FAILED"; exit 1 }
Write-Host "NinjaScript compile check passed (against the installed NinjaTrader assemblies)."
exit 0
