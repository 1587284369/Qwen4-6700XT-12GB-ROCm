# bench-qwen4.ps1 — Qwen4 不同 MoE 卸载策略的速度对比
# 用法: .\bench-qwen4.ps1 -Label "基线" -ExtraArgs @()
param(
    [string]$Label = "baseline",
    [string[]]$ExtraArgs = @()
)

$ErrorActionPreference = 'Continue'
$root = "C:\Users\AgFox_71lhbxo\Documents\deepseek-harness\default-workspace\15-本地模型服务"
$vk   = Join-Path $root "tools\vulkan"
$m1   = Join-Path $root "models\Qwen4-35B-A3B-UD-IQ3_XXS\Qwen4-35B-A3B-UD-IQ3_XXS-00001-of-00002.gguf"
$tag  = ($Label -replace '[^\w]', '_')
$log  = Join-Path $root "bench-$tag.log"

# 清场
Get-Process -Name "llama-server" -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 3

$argv = @(
    "-m", $m1, "--host", "127.0.0.1", "--port", "8099",
    "-ngl", "999", "-c", "4096", "-fa", "on", "--jinja",
    "-lzm", "on", "-lm", "mmap", "--no-warmup", "--no-reasoning-preserve", "-v"
) + $ExtraArgs

$sw = [System.Diagnostics.Stopwatch]::StartNew()
$p = Start-Process -FilePath (Join-Path $vk "llama-server.exe") -ArgumentList $argv `
     -PassThru -NoNewWindow -RedirectStandardOutput $log -RedirectStandardError "$log.err"

$ready = $false
for ($i = 0; $i -lt 120; $i++) {
    Start-Sleep -Seconds 2
    try { $null = Invoke-RestMethod "http://127.0.0.1:8099/health" -TimeoutSec 3; $ready = $true; break } catch {}
}
$loadSec = [math]::Round($sw.Elapsed.TotalSeconds, 1)

if (-not $ready) {
    "【$Label】加载失败"
    Get-Content "$log.err" -Tail 15 | ForEach-Object { "  $_" }
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    return
}

# 从日志抓内存布局
$layout = @{}
Get-Content "$log.err" -ErrorAction SilentlyContinue | ForEach-Object {
    if ($_ -match 'Vulkan0 model buffer size =\s+([\d.]+) MiB') { $layout['vram'] = [double]$Matches[1] }
    if ($_ -match 'CPU_Mapped model buffer size =\s+([\d.]+) MiB') { $layout['mapped'] = ($layout['mapped'] + [double]$Matches[1]) }
}

# 固定请求：跑 2 次取第 2 次（第 1 次含预热）
$body = @{
    messages = @(@{ role = 'user'; content = '用三句话解释什么是混合专家模型。' })
    max_tokens = 64
    temperature = 0.7
    stream = $false
} | ConvertTo-Json -Depth 6

$results = @()
for ($r = 1; $r -le 2; $r++) {
    $sw2 = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        $resp = Invoke-RestMethod "http://127.0.0.1:8099/v1/chat/completions" -Method Post `
                -Body $body -ContentType "application/json" -TimeoutSec 600
        $sw2.Stop()
        $ct = $resp.usage.completion_tokens
        $pt = $resp.usage.prompt_tokens
        $results += [pscustomobject]@{
            Round = $r
            Prompt = $pt
            Completion = $ct
            Sec = [math]::Round($sw2.Elapsed.TotalSeconds, 1)
            TokPerSec = [math]::Round($ct / $sw2.Elapsed.TotalSeconds, 2)
        }
    } catch {
        $sw2.Stop()
        $results += [pscustomobject]@{ Round = $r; Prompt = 0; Completion = 0; Sec = [math]::Round($sw2.Elapsed.TotalSeconds,1); TokPerSec = 0 }
    }
}

Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3

# 显存占用实测
$vramInfo = ''
Get-Content "$log.err" -ErrorAction SilentlyContinue | Select-String 'common_memory_breakdown_print' -Context 0,3 |
    Select-Object -Last 1 | ForEach-Object { $vramInfo = ($_.Context.PostContext -join ' ').Trim() }

""
"================ $Label ================"
"加载耗时: ${loadSec}s"
if ($layout['vram'])   { "显存占用: $($layout['vram']) MiB" }
if ($layout['mapped']) { "CPU映射 : $([math]::Round($layout['mapped'],1)) MiB" }
$results | Format-Table -AutoSize | Out-String
$best = ($results | Sort-Object TokPerSec -Descending | Select-Object -First 1)
"最佳: $($best.TokPerSec) tok/s"
""
