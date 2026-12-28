param([string]$Source='Verto-RING-10-Delta.vt',[string]$ELF='Verto-RING-10-Delta.elf')
$ErrorActionPreference='Stop'
$env:POWERSHELL_TELEMETRY_OPTOUT='1'
Set-Location $PSScriptRoot
$cs=[IO.File]::ReadAllText((Resolve-Path ./RV.cs)).Replace('public static class Probe {','public static class Probe { public static long marker;').Replace('status=(int)x[10]&255;',@'
status=(int)x[10]&255;
marker=-1;
if(status!=0){
 long Load(long p){if(p<0||p>=8589934592L||mem[p>>sh]==null)return 0;return mem[p>>sh][(p>>3)&mask];}
 marker=(Load(Load(Load(Load(x[9]+16)+8)+8)+8)>>8)&255;
}
'@)
Add-Type -TypeDefinition $cs -CompilerOptions '/optimize'
$groups=node --permission --allow-fs-read=. ./Fixtures.mjs $Source | ConvertFrom-Json
if($LASTEXITCODE -ne 0 -or $groups.Count -ne 6){throw 'fixtures'}
$machine=[IO.File]::ReadAllBytes((Resolve-Path $ELF))
foreach($g in $groups){
 $guest=[Probe]::Run($machine,[Probe]::E($g.source))
 if([Probe]::status){throw "compilation $($g.name)"}
 if($g.fixture){
  $guest=[Probe]::Run($guest,[Probe]::E("`nMain xs => xs`n"))
  if([Probe]::status){throw "backend $($g.name)"}
 }
 $count=0
 foreach($t in $g.checks){
  $out=[Probe]::Run($guest,[byte[]]$t.input)
  if([Probe]::status -ne $t.status -or ($out -join ',') -ne ($t.output -join ',') -or ($null -ne $t.marker -and [Probe]::marker -ne $t.marker) -or ($t.name -eq 75 -and [Probe]::marker -eq 65)){
   throw "$($g.name) $($t.name): actual $([Probe]::status) $out $([Probe]::marker), expected $($t.status) $($t.output) $($t.marker)"
  }
  $count++
 }
 Write-Output "$($g.name) passed $count, guest $($guest.Length) bytes"
 if(!$g.fixture){
  foreach($prefix in @(@(255),@(254,0),@(254,1))){
   foreach($bit in 0,1){
    $peaks=foreach($n in 32,8192){
     $data=[byte[]]($prefix+(@($bit)*$n))
     $out=[Probe]::Run($guest,$data)
     if([Probe]::status -or ($out -join ',') -ne '89'){throw 'depth'}
     [Probe]::stack
    }
    if($peaks[0] -ne $peaks[1]){throw 'peak'}
    Write-Output "$($g.name) $prefix $bit peak(32,8192) $peaks"
   }
  }
 }
}
