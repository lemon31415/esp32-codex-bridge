# 喇叭试听：把 scripts\tts_sample.txt 的内容送给板子播报
# 想改内容，直接用 VS Code 编辑 tts_sample.txt 就行
$root = Split-Path -Parent $PSScriptRoot
$src  = Join-Path $PSScriptRoot "tts_sample.txt"
$dst  = Join-Path $root "data\tts_test.txt"

if (-not (Test-Path $src)) {
    Write-Host "找不到 tts_sample.txt"
    Start-Sleep -Seconds 3
    exit
}
if (-not (Test-Path (Join-Path $root "data"))) {
    New-Item -ItemType Directory -Path (Join-Path $root "data") | Out-Null
}
Copy-Item $src $dst -Force
Write-Host ""
Write-Host "已提交，约 1 秒后开始播报。"
Write-Host "若没声音：检查桥接服务是否在运行、板子屏幕是否显示已连接。"
Start-Sleep -Seconds 4
