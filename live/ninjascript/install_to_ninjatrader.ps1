# PropKilla - copy the NinjaScript files into NinjaTrader 8's Custom folder.
# Connor runs this himself (Claude never does: it writes outside the project folder).
#
#   powershell -ExecutionPolicy Bypass -File live\ninjascript\install_to_ninjatrader.ps1
#
# Then in NinjaTrader: New > NinjaScript Editor > press F5 to compile.
# Re-run after every change to the .cs files. Existing PropKilla files are overwritten; nothing else is touched.
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$custom = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "NinjaTrader 8\bin\Custom"
if (-not (Test-Path $custom)) { Write-Host "NinjaTrader 8 Custom folder not found at $custom. Install and start NinjaTrader 8 once."; exit 2 }

$addon = Join-Path $custom "AddOns\PropKilla"
$strat = Join-Path $custom "Strategies"
New-Item -ItemType Directory -Force $addon | Out-Null
Copy-Item (Join-Path $here "Core\*.cs") $addon -Force
Copy-Item (Join-Path $here "Strategies\PropKilla*.cs") $strat -Force
Write-Host "Copied core files to   $addon"
Write-Host "Copied strategies to   $strat"

$userDir = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "NinjaTrader 8\PropKilla"
New-Item -ItemType Directory -Force $userDir | Out-Null
$news = Join-Path $userDir "news_events.csv"
if (-not (Test-Path $news)) {
    Copy-Item (Join-Path $here "news_events.sample.csv") $news
    Write-Host "Created a sample news calendar at $news (edit it: the sample dates are examples only)"
}
Write-Host "Next: open NinjaTrader > New > NinjaScript Editor > F5 to compile."
