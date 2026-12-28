#requires -Version 7.2
# Run in a new pwsh process. The project seed is interpreted as RV64I data.
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '../../../..')).Path
$work=New-Item -ItemType Directory -Path (Join-Path $root "build/ring-delta/$([guid]::NewGuid())")
Write-Host "Replay in $work"
Get-ChildItem -LiteralPath $PSScriptRoot -File |
    Where-Object { $_.Extension -in '.vt','.mjs','.cs','.ps1' -and $_.Name -ne 'Check.ps1' } |
    Copy-Item -Destination $work
Copy-Item -LiteralPath (Join-Path $root 'source/Language/Core/source/Rewrite.vt') -Destination $work
Copy-Item -LiteralPath (Join-Path $PSScriptRoot '../run.py') -Destination $work
Set-Location $work
Add-Type -Path ./RV.cs -CompilerOptions '/optimize'
$compiler=[IO.File]::ReadAllBytes((Join-Path $root 'tool/seed.elf'))
$source=[IO.File]::ReadAllBytes((Resolve-Path 'Verto-RING-10-Share.vt'))
foreach ($generation in 1,2) {
    $compiler=[Probe]::Run($compiler,$source)
    if ([Probe]::status) { throw "Share bootstrap $generation" }
}
[IO.File]::WriteAllBytes((Join-Path $work 'Verto-RING-10-Share.elf'),$compiler)
function Invoke-Experiment([string]$script,[string]$log,[string[]]$options=@()) {
    pwsh -NoProfile -File $script @options | Set-Content -LiteralPath $log -Encoding utf8NoBOM
    if ($LASTEXITCODE) { throw "Failed $script, see $work/$log" }
    Write-Host "Passed $script $options"
}
Invoke-Experiment ./Audit.ps1 measurements.jsonl
Invoke-Experiment ./Peak.ps1 peak.json
Invoke-Experiment ./Test.ps1 tests.log
Invoke-Experiment ./Depth.ps1 depth.log
Invoke-Experiment ./Stress.ps1 stress.log
Invoke-Experiment ./Stress.ps1 pressure.log @('-SingleSlot')
Invoke-Experiment ./Ages.ps1 ages.log @('-Runner','./Witness.cs')
Invoke-Experiment ./High.ps1 high.log
node --permission --allow-fs-read=. ./Verify.mjs
if ($LASTEXITCODE) { throw 'Verification failed' }
foreach ($name in 'measurements.jsonl','peak.json') {
    $expected=(Get-Content -LiteralPath (Join-Path $PSScriptRoot $name) -Raw).Replace("`r`n","`n").TrimEnd()
    $actual=(Get-Content -LiteralPath $name -Raw).Replace("`r`n","`n").TrimEnd()
    if ($actual -cne $expected) { throw "Measured data differ in $name" }
}
Write-Host 'The bootstrap, observation traces, measured totals and peak profile match.'
