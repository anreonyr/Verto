#requires -Version 7.2
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$cs=Get-Content -LiteralPath 'Witness.cs' -Raw
$cs=$cs.Replace('public static class Probe {','public static class Probe { public static long[] peakStats = new long[14];')
$cs=$cs.Replace('maxLive=Math.Max(maxLive,tail);',@'
if(tail>maxLive){
  long[] h=peakStats=new long[14];
  h[0]=sweeps;h[1]=used;h[2]=tail;
  for(int j=0;j<tail;j++){
    int k=work[j], n=inbound[k];
    long t=images[3*k];
    h[3+Math.Min(n,3)]++;
    h[7]=Math.Max(h[7],n);
    h[t==x[25]?8:t==x[3]?9:t==x[24]?10:t==x[4]?11:12]++;
    h[13]+=n;
  }
}
maxLive=Math.Max(maxLive,tail);
'@)
Add-Type -TypeDefinition $cs -CompilerOptions '/optimize'
[Probe]::verify=$true
$elf=[IO.File]::ReadAllBytes((Resolve-Path Verto-RING-10-Delta.elf))
$inputBytes=[IO.File]::ReadAllBytes((Resolve-Path Verto-RING-10-Delta.vt))
$out=[Probe]::Run($elf,$inputBytes)
if([Probe]::status -or ![Linq.Enumerable]::SequenceEqual($out,$elf)){throw 'self'}
$h=[Probe]::peakStats
if($h[2] -ne [Probe]::maxLive -or ($h[3]+$h[4]+$h[5]+$h[6]) -ne $h[2] -or ($h[8]+$h[9]+$h[10]+$h[11]+$h[12]) -ne $h[2]){throw 'peak'}
$names='round','slots','reachable','incoming0','incoming1','incoming2','incoming3plus','mostIncoming','pair','delay','atom','nil','inProgress','edges'
$data=[ordered]@{instructions=[Probe]::steps;frontier=[Probe]::heap}
for($i=0;$i -lt $names.Length;$i++){$data[$names[$i]]=$h[$i]}
$data | ConvertTo-Json -Compress
