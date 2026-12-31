$ErrorActionPreference = 'Stop'

function Get-PayloadHash([string]$FilePath) {
    $hasher = [System.Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($hasher.ComputeHash([System.IO.File]::ReadAllBytes($FilePath)))
    }
    finally {
        $hasher.Dispose()
    }
}

try {
    if ([string]::IsNullOrWhiteSpace($env:APPDATA)) {
        throw '无法获取当前 Windows 用户的 AppData 目录。'
    }
    $fusionRoot = Join-Path $env:APPDATA 'Blackmagic Design\DaVinci Resolve\Support\Fusion'
    $payloadRoot = Join-Path $PSScriptRoot 'Fusion'
    $relativePaths = @(
        'Scripts\Edit\Frosted Photo EXIF.py',
        'Templates\Edit\Effects\Frosted Photo EXIF.setting'
    )

    # Check the complete payload before changing either installed file.
    foreach ($relativePath in $relativePaths) {
        $sourcePath = Join-Path $payloadRoot $relativePath
        if (-not (Test-Path -LiteralPath $sourcePath -PathType Leaf)) {
            throw "缺少文件：$relativePath。请先完整解压 ZIP，再运行安装。"
        }
    }

    $backupRoot = Join-Path $fusionRoot ('Backups\FrostedPhotoEXIF\' + [guid]::NewGuid().ToString('N'))
    $hasBackup = $false
    foreach ($relativePath in $relativePaths) {
        $sourcePath = Join-Path $payloadRoot $relativePath
        $targetPath = Join-Path $fusionRoot $relativePath
        if (Test-Path -LiteralPath $targetPath -PathType Leaf) {
            $sourceHash = Get-PayloadHash $sourcePath
            $targetHash = Get-PayloadHash $targetPath
            if ($sourceHash -eq $targetHash) {
                Write-Host "已是当前版本：$relativePath"
                continue
            }
            $backupPath = Join-Path $backupRoot $relativePath
            New-Item -ItemType Directory -Path (Split-Path -Parent $backupPath) -Force | Out-Null
            Copy-Item -LiteralPath $targetPath -Destination $backupPath -Force
            $hasBackup = $true
        }
        New-Item -ItemType Directory -Path (Split-Path -Parent $targetPath) -Force | Out-Null
        Copy-Item -LiteralPath $sourcePath -Destination $targetPath -Force
        if ((Get-PayloadHash $sourcePath) -ne (Get-PayloadHash $targetPath)) {
            throw "复制后校验失败：$relativePath。请重新安装。"
        }
        Write-Host "已安装：$relativePath"
    }

    Write-Host ''
    Write-Host '安装完成。请重新启动 DaVinci Resolve。' -ForegroundColor Green
    Write-Host '自动读取参数：剪辑页 > 工作区 > 脚本 > Frosted Photo EXIF'
    Write-Host '手动填写参数：在特效库搜索 Frosted Photo EXIF，拖到照片上。'
    Write-Host '自动读取脚本需要 Resolve 能识别的 64 位 Python 3 环境，详见中文说明。'
    if ($hasBackup) {
        Write-Host "旧版文件已备份到：$backupRoot"
    }
    exit 0
}
catch {
    Write-Host ''
    Write-Host ('安装失败：' + $_.Exception.Message) -ForegroundColor Red
    Write-Host '请查看 先读我-安装与使用.txt 中的手动安装方法。'
    exit 1
}
