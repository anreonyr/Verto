$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
Add-Type -Path ./RV.cs -CompilerOptions '/optimize'
$elf=[IO.File]::ReadAllBytes((Resolve-Path Verto-RING-10-Delta.elf))
$inputBytes=[IO.File]::ReadAllBytes((Resolve-Path Verto-RING-10-Share.vt))
$ref=[Probe]::Run($elf,$inputBytes)
if([Probe]::status){throw "reference"}
$expected=[Probe]::heap
foreach($where in @((4294967296L-1048576L),(8589934592L-268435456L))) {
  $copy=$elf.Clone()
  [BitConverter]::GetBytes($where).CopyTo($copy,184)
  $result=[Probe]::Run($copy,$inputBytes)
  $used=[Probe]::heap+268435456-$where
  if([Probe]::status -or $used -ne $expected -or ![Linq.Enumerable]::SequenceEqual($result,$ref)){throw 'high address mismatch'}
  "heapBase=$where end=$($where+$used) frontier=$used peak=$([Probe]::stack) steps=$([Probe]::steps) output=$($result.Length) exact=True"
}
