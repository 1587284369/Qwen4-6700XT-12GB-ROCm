$ErrorActionPreference = 'Continue'
$b = "C:\llamacpp-build\bin"
$core = "C:\rocm\_rocm_sdk_core"
$devel = "C:\rocm\_rocm_sdk_devel"
$libs = "C:\rocm\_rocm_sdk_libraries"
$m2 = "C:\rocm\model\Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf"
$env:PATH = "$devel\bin;$libs\bin;$core\bin;$core\lib\llvm\bin;$env:PATH"
$env:HIP_PATH = $core; $env:ROCM_PATH = $core

$results = @()
foreach ($ctx in @(131072, 196608, 262144, 393216, 524288)) {
  Get-Process -Name "llama-server" -EA SilentlyContinue | Stop-Process -Force
  Start-Sleep -Seconds 3
  $freeRam = [math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,1)
  $log = "C:\rocmtmp\lim-$ctx.log"
  $argv = @("-m",$m2,"--host","127.0.0.1","--port","8099","-ngl","999","-c",$ctx,"-fa","on","--jinja","-lm","mmap","-lzm","on","-ncmoe","12","--no-warmup")
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  $p = Start-Process -FilePath "$b\llama-server.exe" -ArgumentList $argv -PassThru -NoNewWindow -RedirectStandardOutput $log -RedirectStandardError "$log.err"
  $ok = $false
  for ($i=0; $i -lt 180; $i++) {
    Start-Sleep -Seconds 2
    if ($p.HasExited) { break }
    try { $null = Invoke-RestMethod "http://127.0.0.1:8099/health" -TimeoutSec 2; $ok=$true; break } catch {}
  }
  $sw.Stop()
  $loadSec = [math]::Round($sw.Elapsed.TotalSeconds,1)

  if ($p.HasExited) {
    $errLine = (Get-Content "$log.err" -EA SilentlyContinue | Select-String -Pattern 'cannot meet free memory|need to reduce|out of memory|error' -CaseSensitive:$false | Select-Object -First 1).Line
    "  c=$ctx  CRASH exit=$($p.ExitCode)  $errLine"
    $results += [pscustomobject]@{ Ctx=$ctx; Status='CRASH'; Load=''; Speed=''; KV=''; RAM=''; Note=$errLine }
  } elseif (-not $ok) {
    "  c=$ctx  TIMEOUT"
    $results += [pscustomobject]@{ Ctx=$ctx; Status='TIMEOUT'; Load=''; Speed=''; KV=''; RAM=''; Note='' }
    Stop-Process -Id $p.Id -Force -EA SilentlyContinue
  } else {
    # 取 KV 大小
    $kvLine = (Get-Content "$log.err" -EA SilentlyContinue | Select-String -Pattern 'ROCm0 KV buffer size = ([\d.]+)' | Select-Object -Last 1)
    $kv = if ($kvLine -and $kvLine.Line -match '= ([\d.]+)') { $Matches[1] } else { '?' }
    $procRam = [math]::Round((Get-Process -Id $p.Id).WorkingSet64/1GB,2)
    # 测速
    $body = @{ messages=@(@{role='user';content='详细说明混合专家架构。'}); max_tokens=300; temperature=0.7; stream=$false; min_p=0.01; reasoning_effort='low' } | ConvertTo-Json -Depth 6
    $spd = 0
    try {
      $sw2=[System.Diagnostics.Stopwatch]::StartNew()
      $r = Invoke-RestMethod "http://127.0.0.1:8099/v1/chat/completions" -Method Post -Body $body -ContentType "application/json" -TimeoutSec 1800
      $sw2.Stop()
      $spd = [math]::Round($r.usage.completion_tokens/$sw2.Elapsed.TotalSeconds,2)
    } catch { $spd = -1 }
    "  c=$ctx  OK  load=${loadSec}s  KV=${kv}MiB  RAM=${procRam}GB  ${spd}tok/s  空闲RAM=${freeRam}GB"
    $results += [pscustomobject]@{ Ctx=$ctx; Status='OK'; Load=$loadSec; Speed=$spd; KV=$kv; RAM=$procRam; Note='' }
    Stop-Process -Id $p.Id -Force -EA SilentlyContinue
  }
  Start-Sleep -Seconds 2
}

""
"=== 汇总 ==="
$results | Format-Table -AutoSize
