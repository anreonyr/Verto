#requires -Version 7.2
param(
    [string]$Base = (Join-Path $PSScriptRoot 'Verto-RING-10-Share.elf'),
    [string]$Candidate = (Join-Path $PSScriptRoot 'Verto-RING-10-Delta.elf'),
    [string]$Runner = (Join-Path $PSScriptRoot 'RV.cs'),
    [switch]$BaselineOnly
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
# Guest code stays unchanged. Track the two entry PCs shared by both runtimes.
$code=[IO.File]::ReadAllText((Resolve-Path -LiteralPath $Runner).Path)
$code=$code.Replace('public static class Probe {','public static class Probe { public static long calls, forces;').Replace('long peak=0;','calls=forces=0;long peak=0;').Replace('switch(u&127){','if(pc==65536+900+4)calls++;if(pc==65536+1584+4)forces++;switch(u&127){')
Add-Type -TypeDefinition $code -CompilerOptions '/optimize'
$machines=[ordered]@{Share=[IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Base).Path)}
if(!$BaselineOnly){$machines.Delta=[IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Candidate).Path)}
$latin=[Text.Encoding]::Latin1
$chunk=$latin.GetString([byte[]](0,255,128,65,34,10,13,99,1,2,20,88,5))
$script:checks=0
$script:failures=0

function Test-Depth([string]$name,[string]$body,[int[]]$depths,[scriptblock]$oracle) {
    $src=[Probe]::E("`n"+$body.Replace("`r","")+"`n")
    foreach($version in $machines.Keys){
        $guest=[Probe]::Run($machines[$version],$src)
        if([Probe]::status -or $guest.Length -lt 416){throw "Compilation failed for $name $version"}
        foreach($n in $depths){
            $word=if($name -eq 'History'){($chunk*([Math]::Ceiling($n/$chunk.Length)+1)).Substring(0,$n)}else{'Q'*$n}
            $sample=$latin.GetBytes($word)
            $expected=& $oracle $n $word
            $rc=[int]($null -eq $expected)
            $ans=$latin.GetBytes([string]$expected)
            $bytes=[Probe]::Run($guest,$sample)
            if([Probe]::status -ne $rc -or ![Linq.Enumerable]::SequenceEqual($bytes,$ans)){
                throw "$version $name depth=$n expected status=$rc bytes=$($ans.Length), got status=$([Probe]::status) bytes=$($bytes.Length) prefix=$($latin.GetString($bytes).Substring(0,[Math]::Min(32,$bytes.Length)))"
            }
            $script:checks++
            $script:failures+=$rc
            "$name $version n=$n out=$($bytes.Length) rc=$rc steps=$([Probe]::steps) heap=$([Probe]::heap) peak=$([Probe]::stack) calls=$([Probe]::calls) forces=$([Probe]::forces)"
        }
        [GC]::Collect()
    }
}
$long=0,1,2,127,2048,32767,65536
# An unchanged delayed pair passes through each layer. Both aliases escape.
Test-Depth Forward @"
Main xs => Build (xs,Pair ~)
Pair ~ => (65,66)
Build (~,p) => Both (p,p)
Build ((_ : xs),p) => Build (xs,Keep p)
Keep x => x
Both ((x,y),(z,w)) => (x,w,y,z)
"@ $long {'ABBA'}

# Rebuild the pair on every return. Odd and even depths differ.
Test-Depth Rotate @"
Main xs => Build (xs,Pair ~)
Pair ~ => (65,66)
Build (~,p) => Both (p,p)
Build ((_ : xs),p) => Build (xs,Turn p)
Turn (a,b) => (b,a)
Both ((x,y),(z,w)) => (x,w,y,z)
"@ $long {param($n) if($n%2){'BAAB'}else{'ABBA'}}

# Projection of both aliases must coexist with a direct read of the pair.
Test-Depth Project @"
Main xs => Build (xs,Pair ~)
Pair ~ => (65,66)
Build (~,p) => Both (Flat (p,p),p)
Build ((_ : xs),p) => Build (xs,Turn p)
Turn (a,b) => (b,a)
Flat #bytes => bytes
Both ((x,y,z,w),(a,b)) => (x,w,y,z,a,b)
"@ $long {param($n) if($n%2){'BAABBA'}else{'ABBAAB'}}

# A late failure during output validation must suppress the "OK" prefix.
Test-Depth Reject @"
Main xs => Build (xs,Fault ~)
Fault (0) => 35
Build (~,p) => (79,75 : p)
Build ((_ : xs),p) => Build (xs,Keep p)
Keep x => x
"@ $long {$null}

# The same error stays hidden if both aliases are discarded.
Test-Depth Ignore @"
Main xs => Build (xs,Fault ~)
Fault (0) => 35
Build (~,p) => Drop (p,p)
Build ((_ : xs),p) => Build (xs,Keep p)
Keep x => x
Drop (_,_) => (79,75)
"@ $long {'OK'}

# The waiting argument carries a distinct old byte. Every resume must recover
# that argument before the byte can be appended to the result history.
Test-Depth History @"
Main xs => Build (xs,Seed ~)
Seed ~ => (65,66,~)
Build (~,p) => Both (p,p)
Build ((x : xs),p) => Build (xs,Step (x,p))
Step (x,(a,b,old)) => (b,a,(x : old))
Both ((a,b,old),(c,d,_)) => (a,d,b,c : old)
"@ $long {
    param($n,$word)
    $order=if($n%2){'BAAB'}else{'ABBA'}
    $chars=$word.ToCharArray()
    [Array]::Reverse($chars)
    $order+(-join $chars)
}

$mixed=0,1,2,127,2048,8192
# Finish a two-leaf projection at every level, with two aliases at the root.
Test-Depth Weave @"
Main xs => Build (xs,Pair ~)
Pair ~ => (65,66)
Build (~,p) => Both (p,p)
Build ((_ : xs),p) => Build (xs,Flat (p,~))
Flat #bytes => bytes
Both ((x,y),(z,w)) => (x,w,y,z)
"@ $mixed {'ABBA'}

# The call fails while checking the leaves, before the projection finishes.
Test-Depth FailingProjection @"
Main xs => Build (xs,Fault ~)
Fault (0) => 35
Build (~,p) => (79,75 : p)
Build ((_ : xs),p) => Build (xs,Flat (p,~))
Flat #bytes => bytes
"@ $mixed {$null}

# A chain of ordinary calls dominates the cost of flattening a deep spine.
Test-Depth Spine @"
Main xs => Build (xs,Pair ~)
Pair ~ => (65,66)
Build (~,p) => Flat p
Build ((x : xs),p) => Build (xs,(x,p))
Flat #bytes => bytes
"@ $mixed {param($n) 'Q'*$n+'AB'}

# The first literal mismatches, then both aliases match the second clause.
Test-Depth Retry @"
Main xs => Build (xs,Byte ~)
Byte ~ => 65
Build (~,b) => Read (b,b)
Build ((_ : xs),b) => Build (xs,Keep b)
Keep x => x
Read (66,_) => (78)
Read (65,65) => (89)
Read (_,_) => (78)
"@ $mixed {'Y'}

"PASS $script:checks checks including $script:failures expected clean failures, BaselineOnly=$BaselineOnly"

