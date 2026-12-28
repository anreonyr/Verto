#requires -Version 7.2
# Invoke with pwsh -NoProfile -File ./Stress.ps1 in a fresh process.
param(
    [string]$Base = (Join-Path $PSScriptRoot 'Verto-RING-10-Share.elf'),
    [string]$Candidate = (Join-Path $PSScriptRoot 'Verto-RING-10-Delta.elf'),
    [string]$Runner = (Join-Path $PSScriptRoot 'Witness.cs'),
    [switch]$SingleSlot,
    [switch]$BaselineOnly
)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$code=[IO.File]::ReadAllText((Resolve-Path -LiteralPath $Runner).Path)
# Read the failing argument after guest exit. Neither the compiler nor the
# generated program is modified. The second item of Fault is a one-byte list.
$code=$code.Replace('public static class Probe {','public static class Probe { public static long faultByte;').Replace('return output.ToArray();',@'
faultByte=-1;
if(status!=0) {
  long ReadCell(long p) {
    if(p<0||p>=8589934592L||mem[p>>sh]==null)return 0;
    return mem[p>>sh][(p>>3)&mask];
  }
  faultByte=(ReadCell(ReadCell(ReadCell(ReadCell(x[9]+16)+8)+8)+8)>>8)&255;
}
return output.ToArray();
'@)
if(!$code.Contains('faultByte=-1;')){throw 'Missing Probe exit hook'}
Add-Type -TypeDefinition $code -CompilerOptions '/optimize'
[Probe]::verify=$true
[Probe]::trace=$true
$traces=@{}
$machines=[ordered]@{Share=[IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Base).Path)}
if(!$BaselineOnly){$machines.Delta=[IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Candidate).Path)}
$latin=[Text.Encoding]::Latin1
$period=$latin.GetString([byte[]](255,0,128,65,66,34,10,13,99,1,2,20,88,5,211,45,73))
$checks=0
$failures=0
$programs=0

function Test-Program([string]$name,[string]$body,[scriptblock]$oracle,[int]$fault=-1) {
    $script:programs++
    $src=[Probe]::E([char]10+$body.Replace([string][char]13,'')+[char]10)
    foreach($version in $machines.Keys){
        $guest=[Probe]::Run($machines[$version],$src)
        if([Probe]::status -or $guest.Length -lt 416){throw "Compilation failed for $name $version"}
        $rc=[int]($fault -ge 0)
        # Pressure test only. Change the eligibility window in this copy of the
        # small generated guest. No changes to either compiler or the runner.
        $sizes=0,1,2,4095,8193,16391
        if($SingleSlot){
            $sizes=0,1,2,11,33,65
            if($version -eq 'Delta'){
                $u=[BitConverter]::ToInt32($guest,2472)
                if(($u -band 4095) -ne ((30 -shl 7) + 55)){throw 'unexpected grant opcode'}
                [BitConverter]::GetBytes([int]((32 -shl 20) + (30 -shl 7) + 19)).CopyTo($guest,2472)
            }
        }
        foreach($n in $sizes){
            $word=($period*([Math]::Ceiling($n/$period.Length)+1)).Substring(0,$n)
            $inputBytes=$latin.GetBytes($word)
            $want=$latin.GetBytes([string](& $oracle $word))
            $got=[Probe]::Run($guest,$inputBytes)
            if([Probe]::status -ne $rc -or ![Linq.Enumerable]::SequenceEqual($got,$want) -or [Probe]::faultByte -ne $fault){
                throw "$version $name depth=$n expected rc=$rc bytes=$($want.Length) fault=$fault, got rc=$([Probe]::status) bytes=$($got.Length) fault=$([Probe]::faultByte)"
            }
            $script:checks++
            $script:failures+=$rc
            $key="$name-$n"
            if($version -eq 'Share'){$traces[$key]=[Probe]::events.ToArray()}
            else{
              if(![Linq.Enumerable]::SequenceEqual([int[]]$traces[$key],[Probe]::events.ToArray())){throw "trace mismatch $key"}
              if($n -eq $sizes[-1] -and [Probe]::sweeps -eq 0){throw "no scan $key"}
            }
            "$name $version n=$n out=$($got.Length) rc=$rc fault=$fault steps=$([Probe]::steps) x19Delta=$([Probe]::heap) stack=$([Probe]::stack) scans=$([Probe]::sweeps) reused=$([Probe]::recycled) events=$([Probe]::events.Count)"
        }
    }
}

# A suspended pair is retained by both the original reference and a chain of
# forwarding calls. Read the oldest reference only after forcing the newest.
Test-Program LongAlias @'
Main xs => Seed (xs,Pair ~)
Pair ~ => (65,66)
Seed (xs,p) => Walk (xs,p,p)
Walk (~,old,p) => Read (p,old,p)
Walk ((_ : xs),old,p) => Walk (xs,old,Keep p)
Keep x => x
Read ((a,b),(c,d),(e,f)) => (b,c,d,a,e,f)
'@ {'BABAAB'}

# Every pending return needs its own input byte, across rotations and aliasing.
Test-Program PendingHeads @'
Main xs => Walk (xs,Seed ~)
Seed ~ => (65,66,~)
Walk (~,p) => Read (p,p)
Walk ((x : xs),p) => Walk (xs,Step (x,p))
Step (x,(a,b,tail)) => (b,a,(x : tail))
Read ((a,b,tail),(c,d,_)) => (a,d,b,c : tail)
'@ {
    param($s)
    $prefix=if($s.Length%2){'BAAB'}else{'ABBA'}
    $rev=$s.ToCharArray()
    [Array]::Reverse($rev)
    $prefix+(-join $rev)
}

# Each old head waits for its tail. Include zero, high bytes, and line breaks.
Test-Program CopySpine @'
Main xs => Copy xs
Copy ~ => (33)
Copy (x : xs) => (x : Copy xs)
'@ {param($s) $s+'!'}

# Duplicate the same delayed spine. Its second traversal must still find all
# leaves after the first one has opened them, with an intervening projection.
Test-Program SharedSpine @'
Main xs => Twice (Copy xs)
Copy ~ => (33)
Copy (x : xs) => (x : Copy xs)
Twice p => Flat (p,0,p)
Flat #bytes => bytes
'@ {param($s) $s+'!'+[char]0+$s+'!'}

# Two heads share a single delayed tail. Checking the first head defeats
# the first rule only after its tail has been observed. The matching rule
# reads both tails and reuses the other head.
Test-Program RetrySharedTail @'
Main xs => Seed (Copy xs)
Copy ~ => (33)
Copy (x : xs) => (x : Copy xs)
Seed p => Read ((65 : p),(66 : p))
Read ((65 : (_ : _)),(67 : _)) => (78)
Read ((a : p),(b : q)) => Flat (b,p,a,q)
Flat #bytes => bytes
'@ {param($s) 'B'+$s+'!A'+$s+'!'}

# Both partial results hold references to the same previous pair. Their
# references alternate sides, so a shared predecessor cannot be overwritten.
Test-Program Forks @'
Main xs => Walk (xs,Pair ~)
Pair ~ => (65,66)
Walk (~,p) => Flat (p,p)
Walk ((_ : xs),p) => Walk (xs,Join (Last p,First p))
Join (x,y) => (x,y)
Last (_,y) => y
First (x,_) => x
Flat #bytes => bytes
'@ {param($s) if($s.Length%2){'BABA'}else{'ABAB'}}

# Build independent trees. The first byte decides after pending comparison
# tails have accumulated during the descent through the heads.
$compare=@'
Copy (~,end) => end
Copy ((x : xs),end) => Copy (xs,(end,x))
Same
    row :: @(x,x) => (89)
    _ => (78)
'@
Test-Program DeepEqual ("Main xs => Same ((Copy(xs,65),Copy(xs,65)),~,~)"+[char]10+$compare) {'Y'}
Test-Program DeepMismatch ("Main xs => Same ((Copy(xs,65),Copy(xs,66)),~,~)"+[char]10+$compare) {'N'}

# A mismatched literal ends comparison before either failing tail is needed.
Test-Program SkipTails @'
Main xs => Walk (xs,Fault(~,(76)),Fault(~,(82)))
Walk (~,l,r) => Same (((65 : l),(66 : r)),~,~)
Walk ((_ : xs),l,r) => Walk (xs,Keep l,Keep r)
Keep x => x
Same
    row :: @(x,x) => (89)
    _ => (78)
Fault (0,_) => ~
'@ {'N'}

# A fault captured by two live references must be neither evaluated on
# collection nor published when both references are discarded.
Test-Program HiddenFault @'
Main xs => Start (xs,Fault(~,(76)))
Start (xs,p) => Walk (xs,p,p)
Walk (~,p,q) => Drop (p,q)
Walk ((_ : xs),p,q) => Walk (xs,Keep q,p)
Keep x => x
Drop (_,_) => (79,75)
Fault (0,_) => ~
'@ {'OK'}

# A selected error cannot be retried. A valid output prefix stays buffered.
$observe=@'
Walk (~,l,r) => (79,75,l,r)
Walk ((_ : xs),l,r) => Walk (xs,Keep l,Keep r)
Keep x => x
Fault (0,_) => ~
'@
Test-Program FirstFault ("Main xs => Walk (xs,Fault(~,(76)),Fault(~,(82)))"+[char]10+$observe) {''} 76
Test-Program LaterFault ("Main xs => Walk (xs,65,Fault(~,(82)))"+[char]10+$observe) {''} 82

"PASS $checks checks in $programs programs including $failures expected failures, BaselineOnly=$BaselineOnly, SingleSlot=$SingleSlot"
