$ErrorActionPreference = 'Continue'
$b = "C:\llamacpp-build\bin"
$core = "C:\rocm\_rocm_sdk_core"
$devel = "C:\rocm\_rocm_sdk_devel"
$libs = "C:\rocm\_rocm_sdk_libraries"
$m2 = "C:\rocm\model\Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf"
$env:PATH = "$devel\bin;$libs\bin;$core\bin;$core\lib\llvm\bin;$env:PATH"
$env:HIP_PATH = $core; $env:ROCM_PATH = $core

Get-Process -Name "llama-server" -EA SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 3

"=== 加载 512K 模型 ==="
$log = "C:\rocmtmp\load512.log"
$argv = @("-m",$m2,"--host","127.0.0.1","--port","8099","-ngl","999","-c","524288","-fa","on","--jinja","-lm","mmap","-lzm","on","-ncmoe","12","--no-warmup")
$p = Start-Process -FilePath "$b\llama-server.exe" -ArgumentList $argv -PassThru -NoNewWindow -RedirectStandardOutput $log -RedirectStandardError "$log.err"
$ok=$false
for ($i=0; $i -lt 240; $i++) { Start-Sleep -Seconds 2; if($p.HasExited){break}; try { $null = Invoke-RestMethod "http://127.0.0.1:8099/health" -TimeoutSec 2; $ok=$true; break } catch {} }
if (-not $ok) { "加载失败"; exit }

$llamaPid = $p.Id
"就绪，PID=$llamaPid"
""
"=== 空闲时的占用（模型已加载，无推理）==="
Start-Sleep -Seconds 5
$os = Get-CimInstance Win32_OperatingSystem
$ll = Get-Process -Id $llamaPid
"llama-server: 工作集 $([math]::Round($ll.WorkingSet64/1GB,2)) GB"
"系统空闲内存: $([math]::Round($os.FreePhysicalMemory/1MB,1)) GB"
"CPU 总占用: $((Get-Counter '\Processor(_Total)\% Processor Time' -EA SilentlyContinue).CounterSamples.CookedValue.ToString('N1'))%"
""
"=== 开始持续推理，同时采样 30 秒 ==="
# 后台发起长推理
$body = @{ messages=@(@{role='user';content='详细写一篇 2000 字的关于人工智能发展史的文章。'}); max_tokens=3000; temperature=0.7; stream=$false; min_p=0.01; reasoning_effort='low' } | ConvertTo-Json -Depth 6
$job = Start-Job -ScriptBlock {
  param($port, $body)
  try { Invoke-RestMethod "http://127.0.0.1:$port/v1/chat/completions" -Method Post -Body $body -ContentType "application/json" -TimeoutSec 3000 | Out-Null } catch {}
} -ArgumentList "8099", $body

Start-Sleep -Seconds 5
$samples = @()
for ($i=0; $i -lt 6; $i++) {
  $cpuTotal = (Get-Counter '\Processor(_Total)\% Processor Time' -EA SilentlyContinue).CounterSamples.CookedValue
  $llCPU = (Get-Counter "\Process(llama-server)\% Processor Time" -EA SilentlyContinue).CounterSamples.CookedValue
  $llMem = (Get-Process -Id $llamaPid -EA SilentlyContinue).WorkingSet64/1GB
  $freeRam = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB
  # 磁盘队列
  $diskQ = (Get-Counter '\PhysicalDisk(_Total)\Current Disk Queue Length' -EA SilentlyContinue).CounterSamples.CookedValue
  $samples += [pscustomobject]@{
    T = "[$($i*5)s]"
    CPU总 = [math]::Round($cpuTotal,1)
    llamaCPU = [math]::Round($llCPU,1)
    剩余给别的 = [math]::Round(100-$cpuTotal,1)
    llama内存GB = [math]::Round($llMem,1)
    空闲内存GB = [math]::Round($freeRam,1)
    磁盘队列 = [math]::Round($diskQ,2)
  }
  Start-Sleep -Seconds 5
}
$samples | Format-Table -AutoSize

"=== 推理完成情况 ==="
$state = $job.State
"Job 状态: $state"
if ($state -eq "Completed") {
  $out = Receive-Job $job
  "推理已完成"
} else { "推理仍在进行（说明时间长）" }
Remove-Job $job -Force -EA SilentlyContinue
