param([Parameter(Mandatory=$true)][ValidateSet('Install','Uninstall')][string]$Action)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$lock = $null
$work = $null

function Resolve-Child([string]$Parent, [string]$Relative) {
    if ([string]::IsNullOrWhiteSpace($Relative) -or [IO.Path]::IsPathRooted($Relative) -or $Relative -match '(^|[/\\])\.\.([/\\]|$)|:') {
        throw '补丁清单中的路径无效。'
    }
    $path = [IO.Path]::GetFullPath((Join-Path $Parent $Relative))
    if (!$path.StartsWith($Parent.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) { throw '补丁清单中的路径无效。' }
    $current = $path
    while ($current.Length -gt $Parent.Length) {
        if (Test-Path -LiteralPath $current) {
            if ((Get-Item -LiteralPath $current -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw '补丁路径包含链接。' }
        }
        $current = [IO.Path]::GetDirectoryName($current)
    }
    return $path
}
function Get-Digest([string]$Path) {
    if (![IO.File]::Exists($Path)) { return '' }
    $stream = [IO.File]::OpenRead($Path)
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-','').ToLowerInvariant() }
    finally { $algorithm.Dispose(); $stream.Dispose() }
}
function Copy-Range($InputStream, $OutputStream, [long]$Offset, [long]$Length, [byte[]]$Buffer) {
    if ($Offset -lt 0 -or $Length -lt 0 -or $Length -gt $InputStream.Length - $Offset) { throw '补丁片段超出文件范围。' }
    $InputStream.Position = $Offset
    while ($Length -gt 0) {
        $read = $InputStream.Read($Buffer, 0, [int][Math]::Min($Length,$Buffer.Length))
        if (!$read) { throw '补丁片段不完整。' }
        $OutputStream.Write($Buffer,0,$read)
        $Length -= $read
    }
}
function Replace-File([string]$From,[string]$To) {
    [IO.File]::Replace($From,$To,[NullString]::Value)
}
function Save-State($State) {
    $temp = Join-Path $backup 'state-new.json'
    $State | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $temp -Encoding UTF8
    if ([IO.File]::Exists($statePath)) { Replace-File $temp $statePath }
    else { [IO.File]::Move($temp,$statePath) }
}

try {
    if (@(Get-Process -Name Ember -ErrorAction SilentlyContinue).Count) { throw '请先退出 Ember。' }
    $delta = Get-Content -LiteralPath (Resolve-Child $root '汉化文件/delta.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($delta.schema -ne 1 -or $delta.steam_build -ne '2430629') { throw '无法识别此补丁。' }
    $backup = Resolve-Child $root '.ember-cn-backup'
    $statePath = Resolve-Child $backup 'state.json'
    $originalDir = Resolve-Child $backup 'original'
    $files = @{}
    foreach ($row in $delta.files) {
        if ($files.ContainsKey($row.path)) { throw '补丁清单含重复文件。' }
        $files[$row.path] = $row
    }
    $exe = $files['Ember.exe']
    if (!$exe) { throw '补丁缺少版本信息。' }
    if (!(Test-Path -LiteralPath (Resolve-Child $root 'Ember.exe') -PathType Leaf)) { throw '请将补丁解压到 Ember.exe 所在目录。' }
    $null = New-Item -Path $backup -ItemType Directory -Force
    $lock = [IO.File]::Open((Resolve-Child $backup 'lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::Write,[IO.FileShare]::None)
    $known = @{}
    if ([IO.File]::Exists($statePath)) {
        $history = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($row in $history.files) { $known[$row.path] = $row }
    } elseif ($Action -eq 'Uninstall') {
        Write-Host '当前目录没有已安装的汉化。'
        return
    }
    if ($Action -eq 'Install') {
        foreach ($path in $known.Keys) {
            if (!$files.ContainsKey($path)) { throw '当前版本的清单缺少旧版管理的文件。' }
        }
        $pathSet = @($files.Keys | Sort-Object)
    } else {
        $pathSet = @($known.Keys | Sort-Object)
    }
    if (!$pathSet.Count) { Write-Host '当前目录没有已安装的汉化。'; return }
    $plan = @()
    foreach ($path in $pathSet) {
        $row = $files[$path]
        $prior = $known[$path]
        $target = Resolve-Child $root $path
        $stored = Resolve-Child $originalDir $path
        $current = Get-Digest $target
        $original = if ($prior) { $prior.original } else { $row.original_sha256 }
        $installed = if ($Action -eq 'Install') { $row.sha256 } else { $original }
        if ($Action -eq 'Install' -and $original -ne $row.original_sha256) { throw "原件版本不一致：$path" }
        if ($current -ne $original -and (!$prior -or $current -notin @($prior.installed,$prior.previous))) {
            throw "游戏文件的版本或内容不符：$path"
        }
        if ($prior -and (Get-Digest $stored) -ne $original) { throw "还原文件不完整：$path" }
        $plan += [pscustomobject]@{path=$path;target=$target;stored=$stored;original=$original;installed=$installed;previous=$current;row=$row}
    }
    $work = Resolve-Child $backup ('staging-' + [Guid]::NewGuid().ToString('N'))
    $null = New-Item -Path $work -ItemType Directory
    foreach ($p in $plan) {
        if (!(Test-Path -LiteralPath $p.stored -PathType Leaf)) {
            $null = New-Item -Path (Split-Path $p.stored -Parent) -ItemType Directory -Force
            [IO.File]::Copy($p.target,$p.stored)
        }
        if ((Get-Digest $p.stored) -ne $p.original) { throw "备份校验失败：$($p.path)" }
    }
    $blob = $null
    try {
        if ($Action -eq 'Install') {
            $blobPath = Resolve-Child $root '汉化文件/payload.bin'
            if ((Get-Digest $blobPath) -ne $delta.payload_sha256) { throw '汉化载荷校验失败。' }
            $blob = [IO.File]::OpenRead($blobPath)
        }
        $buffer = New-Object byte[] (1024*1024)
        foreach ($p in $plan) {
            if ($p.installed -eq $p.previous) { continue }
            $staged = Resolve-Child $work $p.path
            $null = New-Item -Path (Split-Path $staged -Parent) -ItemType Directory -Force
            if ($Action -eq 'Uninstall') { [IO.File]::Copy($p.stored,$staged) }
            else {
                $originalStream = [IO.File]::OpenRead($p.stored)
                try {
                    $out = [IO.File]::Open($staged,[IO.FileMode]::CreateNew)
                    try {
                        foreach ($part in $p.row.operations) {
                            switch ($part[0]) {
                                'base' { Copy-Range $originalStream $out $part[1] $part[2] $buffer }
                                'patch' { Copy-Range $blob $out $part[1] $part[2] $buffer }
                                default { throw '未知的补丁片段。' }
                            }
                        }
                    } finally { $out.Dispose() }
                } finally { $originalStream.Dispose() }
            }
            if ((Get-Digest $staged) -ne $p.installed) { throw "重建文件校验失败：$($p.path)" }
        }
    } finally { if ($blob) { $blob.Dispose() } }
    if (@(Get-Process -Name Ember -ErrorAction SilentlyContinue).Count) { throw '请先退出 Ember。' }
    $transition = @($plan | Select-Object path,original,installed,previous)
    Save-State @{files=$transition}
    foreach ($p in $plan) {
        if ((Get-Digest $p.target) -ne $p.previous) { throw "游戏文件在安装时发生变动：$($p.path)" }
        if ($p.installed -ne $p.previous) { Replace-File (Resolve-Child $work $p.path) $p.target }
    }
    if ($Action -eq 'Uninstall') { Save-State @{files=@()}; Write-Host '汉化已卸载。' }
    else { Write-Host '汉化已安装，可以从 Steam 启动游戏。' }
} catch {
    Write-Host $_.Exception.Message
    exit 1
} finally {
    if ($lock) { $lock.Dispose() }
    if ($work -and [IO.Directory]::Exists($work)) { [IO.Directory]::Delete($work,$true) }
}
