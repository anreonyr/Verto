$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
Add-Type -Path ./Witness.cs -CompilerOptions '/optimize'
function Read-Bytes($k){[IO.File]::ReadAllBytes((Resolve-Path $k))}
function Get-Digest([byte[]]$bytes){[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)).ToLowerInvariant()}
$expected=@{}
function Invoke-Check([string]$name,[byte[]]$elf,[byte[]]$src,[bool]$trace=$false){
 [Probe]::verify=$true
 [Probe]::trace=$trace
 $r=[Probe]::Run($elf,$src)
 if([Probe]::status -ne 0){throw "failed $name"}
 $stat=[ordered]@{
  task=$name;instructions=[Probe]::steps;logicalBytes=24*[Probe]::requests
  heapPeak=[Probe]::heap;stack=[Probe]::stack;running=$elf.Length;output=$r.Length;hash=(Get-Digest $r)
  requests=[Probe]::requests;reused=[Probe]::recycled;freed=[Probe]::released;freeAtExit=[Probe]::slotsLeft
  cellBytes=[Probe]::slotBytes;requestedBytes=[Probe]::slotBytes*[Probe]::requests;fullPasses=[Probe]::fullPasses;rounds=[Probe]::sweeps;
  candidates=[Probe]::candidates;skipped=[Probe]::skipped;expanded=[Probe]::expanded;changed=[Probe]::changed;cascades=[Probe]::cascades;credited=[Probe]::credited;revoked=[Probe]::revoked
  grants=[Probe]::grants;largestLiveAtScan=[Probe]::maxLive;scanInstructions=[Probe]::passSteps
  hostSlotsChecked=[Probe]::scanWork;repeatReferences=[Probe]::aliases
  creates=[Probe]::captures;opens=[Probe]::opens;stackStores=[Probe]::writes;comparisonScratch=[Probe]::spare
 }
 if ($trace){
  $rec=[Probe]::events.ToArray()
  [byte[]]$buf=[byte[]]::new(4*$rec.Length)
  [Buffer]::BlockCopy($rec,0,$buf,0,$buf.Length)
  $stat.events=$rec.Length
  $stat.eventHash=Get-Digest $buf
  $reference=@{fixed='baseline';generation3='generation2';bridge='cross'}[$name]
  if($null -eq $reference){$script:expected[$name]=$buf}
  elseif (![Linq.Enumerable]::SequenceEqual([byte[]]$script:expected[$reference],$buf)){throw "event mismatch $name"}
 }
 Write-Host ($stat|ConvertTo-Json -Compress)
 return ,$r
}
function Assert-Identical([byte[]]$a,[byte[]]$b){if(![Linq.Enumerable]::SequenceEqual($a,$b)){throw "ELF mismatch"}}
$old=Read-Bytes "Verto-RING-10-Share.elf"
$before=Read-Bytes "Verto-RING-10-Share.vt"
$after=Read-Bytes "Verto-RING-10-Delta.vt"
if((Get-Digest $old) -ne 'a428034382be31e85eda999d3fdef087a6c05dd67036e47ee8b1ba414b9b773a'){throw 'seed'}
if((Get-Digest $before) -ne '97b6d438384af2f77226e27fc12f11f6b98f4a65d3993d06736b3985e27609d2'){throw 'source'}
Assert-Identical $old (Invoke-Check baseline $old $before $true)
$g1=Invoke-Check generation1 $old $after
$g2=Invoke-Check generation2 $g1 $after $true
$g3=Invoke-Check generation3 $g2 $after $true
Assert-Identical $g2 $g3
$cross=Invoke-Check cross $g3 $before $true
$other=Invoke-Check bridge $g1 $before $true
Assert-Identical $cross $other
Assert-Identical $old (Invoke-Check fixed $cross $before $true)
$path=Join-Path $PSScriptRoot "Verto-RING-10-Delta.elf"
if(Test-Path $path){Assert-Identical $g3 (Read-Bytes $path)}else{[IO.File]::WriteAllBytes($path,$g3)}
