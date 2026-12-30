# Windows byte services for the same standalone driver as tool/build.
# Keep stdin and stdout as binary streams even on Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($env:OS -ne 'Windows_NT' -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') {
    throw 'Expected Windows x86-64'
}
$root = [IO.Directory]::GetParent($PSScriptRoot).FullName
$out = [IO.Path]::Combine($root, 'build', 'WindowsX64')
$work = [IO.Path]::Combine($out, '.work.' + [Guid]::NewGuid().ToString('N'))
$clock = [Diagnostics.Stopwatch]::StartNew()
$utf = [Text.UTF8Encoding]::new($false, $true)

function Get-Budget {
    $left = 900000 - $clock.ElapsedMilliseconds
    if ($left -le 0) { throw 'Time budget exhausted' }
    return [int]$left
}

function Get-Slot([string]$name) {
    if ($name -cnotmatch '^[a-z0-9]+\z') { throw 'Invalid slot' }
    return [IO.Path]::Combine($work, $name + '.exe')
}

function Join-Component([string]$parent, [string]$part) {
    if (!$part -or $part.EndsWith(' ') -or $part.EndsWith('.') -or
        $part.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0 -or
        $part -match '^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9\u00b9\u00b2\u00b3]) *(\.|$)') {
        throw "Invalid Windows path component $part"
    }
    return [IO.Path]::Combine($parent, $part)
}

function Assert-Plain([string]$path) {
    if ([IO.File]::GetAttributes($path) -band [IO.FileAttributes]::ReparsePoint) {
        throw "Reparse point $path"
    }
}

function Invoke-Bytes([string]$exe, [byte[]]$bytes, [IO.Stream]$destination) {
    $p = [Diagnostics.Process]::new()
    $p.StartInfo.FileName = $exe
    $p.StartInfo.WorkingDirectory = $work
    $p.StartInfo.UseShellExecute = $false
    $p.StartInfo.RedirectStandardInput = $true
    $p.StartInfo.RedirectStandardOutput = $true
    if ($p.StartInfo.PSObject.Properties['StandardInputEncoding']) {
        $p.StartInfo.StandardInputEncoding = $utf
    }
    try {
        $null = Get-Budget
        if (!$p.Start()) { throw "Cannot start $exe" }
        try {
            $read = $p.StandardOutput.BaseStream.CopyToAsync($destination)
            $pipe = $p.StandardInput.BaseStream
            if (!$pipe.WriteAsync($bytes, 0, $bytes.Length).Wait((Get-Budget))) { throw 'Write timeout' }
            $pipe.Close()
            if (!$p.WaitForExit((Get-Budget))) { throw 'Process timeout' }
            if (!$read.Wait((Get-Budget))) { throw 'Read timeout' }
            if ($p.ExitCode -ne 0) {
                throw "$([IO.Path]::GetFileName($exe)) failed with status $($p.ExitCode) on $($bytes.Length) input bytes"
            }
        } finally {
            if (!$p.HasExited) { $p.Kill(); $p.WaitForExit() }
        }
    } finally { $p.Dispose() }
}

function Read-Field([IO.MemoryStream]$request) {
    $body = $request.GetBuffer()
    $start = [int]$request.Position
    $end = [Array]::IndexOf($body, [byte]0, $start)
    if ($end -lt $start -or $end -ge $request.Length) { throw 'Truncated service request' }
    $request.Position = $end + 1
    return $utf.GetString($body, $start, $end - $start)
}

function Save-Result([string]$slot, [string]$name) {
    $parts = $name.Split('/')
    $dir = $out
    if ($parts.Length -eq 2) {
        $dir = Join-Component $out $parts[0]
        $null = [IO.Directory]::CreateDirectory($dir)
        Assert-Plain $dir
    } elseif ($parts.Length -ne 1) { throw 'Invalid output path' }
    $path = Join-Component $dir $parts[-1]
    $staged = [IO.Path]::Combine($work, 'staged')
    [IO.File]::Copy((Get-Slot $slot), $staged)
    if ([IO.File]::Exists($path)) {
        Assert-Plain $path
        $backup = [IO.Path]::Combine($work, [IO.Path]::GetRandomFileName())
        $null = Get-Budget
        [IO.File]::Replace($staged, $path, $backup)
    } else {
        $null = Get-Budget
        [IO.File]::Move($staged, $path)
    }
    Write-Output $path
}

# On .NET Framework Process.Start creates an auto-flushing StreamWriter
# before exposing BaseStream. Its encoding must have an empty preamble.
$previous = [Console]::InputEncoding
$null = [IO.Directory]::CreateDirectory($work)
try {
    [Console]::InputEncoding = $utf
    $seed = Get-Slot '0'
    [IO.File]::Copy([IO.Path]::Combine($PSScriptRoot, 'seed-windows-x64.exe'), $seed)
    $driver = Get-Slot 'driver'
    $stream = [IO.File]::Create($driver)
    try { Invoke-Bytes $seed ([IO.File]::ReadAllBytes("$PSScriptRoot\Build.vt")) $stream }
    finally { $stream.Dispose() }

    $next = [IO.MemoryStream]::new()
    $request = [IO.MemoryStream]::new()
    foreach ($field in (@('+WindowsX64') + $args)) {
        $bytes = $utf.GetBytes($field)
        $next.Write($bytes, 0, $bytes.Length)
        $next.WriteByte(0)
    }
    while ($true) {
        $request.SetLength(0)
        Invoke-Bytes $driver $next.ToArray() $request
        $request.Position = 0
        $op = Read-Field $request
        $a = Read-Field $request
        $b = Read-Field $request
        $size = [int](Read-Field $request)
        if ($size -lt 0 -or $size -gt $request.Length - $request.Position) { throw 'Truncated continuation' }
        $next.SetLength(0)
        $next.Write($request.GetBuffer(), [int]$request.Position, $size)
        $request.Position += $size

        switch -CaseSensitive ($op) {
            'R' {
                $path = $root
                foreach ($part in $a.Split('/')) {
                    $path = Join-Component $path $part
                    Assert-Plain $path
                }
                $bytes = [IO.File]::ReadAllBytes($path)
                $next.Write($bytes, 0, $bytes.Length)
            }
            { $_ -ceq 'W' -or $_ -ceq 'A' } {
                $mode = if ($op -ceq 'W') { [IO.FileMode]::Create } else { [IO.FileMode]::Append }
                $stream = [IO.File]::Open((Get-Slot $a), $mode, [IO.FileAccess]::Write)
                try { $request.CopyTo($stream) } finally { $stream.Dispose() }
            }
            'X' { Invoke-Bytes (Get-Slot $a) ([IO.File]::ReadAllBytes((Get-Slot $b))) $next }
            'C' {
                $same = [Collections.StructuralComparisons]::StructuralEqualityComparer.Equals(
                    [IO.File]::ReadAllBytes((Get-Slot $a)), [IO.File]::ReadAllBytes((Get-Slot $b)))
                $next.WriteByte([byte]$same)
            }
            'P' { Save-Result $a $b }
            'L' { Write-Output $a }
            'D' { $null = Get-Budget; if ($a) { Write-Output $a }; return }
            'E' { throw "Build failed ($a)" }
            default { throw "Unknown service $op" }
        }
    }
} finally {
    [Console]::InputEncoding = $previous
    [IO.Directory]::Delete($work, $true)
}
