#requires -Version 7.2
# Run in a fresh pwsh process. RV.cs checks program results. A compatible
# Witness.cs can additionally check collection, reuse and observation order.
param(
    [string]$Base = (Join-Path $PSScriptRoot 'Verto-RING-10-Share.elf'),
    [string]$Candidate = (Join-Path $PSScriptRoot 'Verto-RING-10-Delta.elf'),
    [string]$Runner = (Join-Path $PSScriptRoot 'RV.cs'),
    [int[]]$Depths = @(0,1,7,8193,16391),
    [switch]$BaselineOnly
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
if(!$Depths.Length -or @($Depths | Where-Object {$_ -lt 0}).Count){throw 'Expected nonnegative depths'}
$code=[IO.File]::ReadAllText((Resolve-Path -LiteralPath $Runner).Path)
Add-Type -TypeDefinition $code -CompilerOptions '/optimize'
$hasTrace=$null -ne [Probe].GetField('trace') -and $null -ne [Probe].GetField('events')
$hasCounts=$null -ne [Probe].GetField('sweeps') -and $null -ne [Probe].GetField('recycled')
if($null -ne [Probe].GetField('verify')){[Probe]::verify=$true}
$machines=[ordered]@{Base=[IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Base).Path)}
if(!$BaselineOnly){$machines.Candidate=[IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Candidate).Path)}
$checks=0
$programs=0

# Every step constructs a temporary pair of pairs, demands its shape and
# discards it. No branch reads the payload before the counter runs out.
$work=@'
Wait (~,p) => p
Wait ((x : xs),p) => Spend (Pad x,xs,p)
Pad x => ((x,x),(x,x))
Spend (((_,_),(_,_)),xs,p) => Wait (xs,p)
'@
function Test-Age([string]$name,[string]$body,[scriptblock]$oracle) {
    $script:programs++
    $src=[Probe]::E([char]10+($work+[char]10+$body).Replace([string][char]13,'')+[char]10)
    $traces=@{}
    foreach($version in $machines.Keys){
        if($hasTrace){[Probe]::trace=$false}
        $guest=[Probe]::Run($machines[$version],$src)
        if([Probe]::status -or !$guest.Length){throw "Compilation failed for $name $version"}
        if($hasTrace){[Probe]::trace=$true}
        foreach($n in $Depths){
            # Independent binary sentinels. An incorrect alias cannot hide by
            # returning the same byte from the other side of a pair.
            $bytes=[byte[]]::new($n+2)
            $x=$n%113
            $y=255-$x
            $bytes[0]=$x
            $bytes[1]=$y
            for($i=0;$i -lt $n;$i++){$bytes[$i+2]=(73*$i+19)%256}
            $want=[byte[]](& $oracle $x $y)
            $actual=[Probe]::Run($guest,$bytes)
            if([Probe]::status -or ![Linq.Enumerable]::SequenceEqual($actual,$want)){
                throw "$name $version n=$n expected [$want], received [$actual] status=$([Probe]::status)"
            }
            $details=''
            if($hasTrace){
                $events=[Probe]::events.ToArray()
                if($version -eq 'Base'){$traces[$n]=$events}
                elseif(![Linq.Enumerable]::SequenceEqual([int[]]$traces[$n],$events)){
                    throw "$name $version n=$n capture or first-open order changed"
                }
                $details+=" events=$($events.Length)"
                if($name -eq 'OldDelay'){
                    # The first capture belongs to Publish. Its aliases must
                    # stay suspended through the first n Pad observations.
                    $at=[Array]::IndexOf($events,1)
                    if($at -lt 0){throw "Missing first capture in $name $version n=$n"}
                    $opened=0
                    for($i=0;$i -le $at;$i++){if($events[$i] -gt 0){$opened++}}
                    if($opened -le $n){throw "Premature observation in $name $version n=$n"}
                    $details+=" rootOpenOrdinal=$opened"
                }
            }
            if($hasCounts){
                if($version -eq 'Candidate' -and $n -ge 127 -and ([Probe]::sweeps -lt 2 -or [Probe]::recycled -lt 2)){
                    throw "$name n=$n insufficient reuse pressure"
                }
                $details+=" sweeps=$([Probe]::sweeps) reused=$([Probe]::recycled)"
            }
            $script:checks++
            "$name $version n=$n out=[$actual] steps=$([Probe]::steps) heap=$([Probe]::heap) stack=$([Probe]::stack)$details"
        }
    }
}

# The same delayed root is held through three distinct tail links. First
# open only its left child. The right child is born during publication and
# must survive a second round without a direct reference to the new child.
Test-Age OldDelay @'
Main (x,y : xs) => Seed (xs,Publish (x,y))
Seed (xs,d) => First Wait (xs,((65 : d),(66 : d),(67 : d),xs))
Publish (x,y) => ((x,y),Later (y,x))
Later (v,w) => (v,33,w)
First ((i : ((x,y),_)),b,c,xs) => Last Wait (xs,(b,c,i,x,y))
Last ((j : (_,(v,t,w))),(k : ((a,b),_)),i,x,y) => (i,x,y,j,v,t,w,k,b,a)
'@ {param($x,$y) 65,$x,$y,66,$y,33,$x,67,$y,$x}

# The first rule opens the shared result but mismatches its terminal byte.
# After another round of allocations, retry through a different parent.
Test-Age OtherHolder @'
Main (x,y : xs) => Seed (xs,Build (x,y))
Seed (xs,d) => Try Wait (xs,((31 : d),(32 : d),xs))
Build (x,y) => (x,(y,88))
Try ((31 : (_,(_,89))),_,_) => (0)
Try (_,q,xs) => Read Wait (xs,q)
Read (tag : (x,(y,t))) => (tag,y,x,t)
'@ {param($x,$y) 32,$y,$x,88}

# A failed comparison discards its pending tails, including a suspended
# error. Neither the failed comparison nor a scan may observe that error.
Test-Age AbandonTail @'
Main (x,y : xs) => Seed (xs,Build (x,y))
Seed (xs,d) => Try Wait (xs,(((d : Bad ~),((0,0) : Bad ~)),(71 : d),xs))
Build (x,y) => (x,y)
Bad (0) => (0)
Try
    row :: @(p,p) => (0)
    (_,q,xs) => Read Wait (xs,q)
Read (tag : (x,y)) => (tag,x,0,y)
'@ {param($x,$y) 71,$x,0,$y}

# The output parent holds an old, nonconstant head while the suspended tail
# runs two waves of work before constructing the final suffix.
Test-Age PendingParent @'
Main (x,y : xs) => (x : Finish Wait (xs,(xs,x,y)))
Finish (xs,x,y) => (y : Last Wait (xs,(x,y)))
Last (x,y) => (42,y,0,x)
'@ {param($x,$y) $x,$y,42,$y,0,$x}

# Once the old parent is dropped, only a projected grandchild and its
# alias survive. A second allocation wave runs before either is observed.
Test-Age HandOff @'
Main (x,y : xs) => Start Wait (xs,(Parent (x,y),xs))
Parent (x,y) => (Bad ~,(77,Child (x,y)))
Child (x,y) => (y,78,x)
Bad (0) => ~
Start ((_,(tag,d)),xs) => Read Wait (xs,((tag : d),(79 : d)))
Read ((t : (a,b,c)),(u : (x,y,z))) => (t,a,b,c,u,z,y,x)
'@ {param($x,$y) 77,$y,78,$x,79,$x,78,$y}

# A shape test publishes two new subtrees. Open them in the reverse order
# of construction with a fresh delay between reads, then revisit the root.
Test-Age OldToYoung @'
Main (x,y : xs) => Seed (xs,Root (x,y))
Root (x,y) => (Left (x,y),Right (y,x))
Left (x,y) => (76,x,y)
Right (y,x) => (82,y,x)
Seed (xs,d) => Open Wait (xs,(d,d,xs))
Open ((_,_),old,xs) => Second Wait (xs,(old,old,xs))
Second ((_,(tag,y,x)),old,xs) => Third Wait (xs,(old,tag,y,x))
Third (((l,a,b),(r,c,d)),tag,y,x) => (tag,y,x,l,a,b,r,c,d)
'@ {param($x,$y) 82,$y,$x,76,$x,$y,82,$y,$x}

"PASS $checks checks in $programs programs, BaselineOnly=$BaselineOnly counters=$hasCounts trace=$hasTrace"
