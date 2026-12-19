$ErrorActionPreference = 'Continue'
$b = "C:\llamacpp-build\bin"
$core = "C:\rocm\_rocm_sdk_core"
$devel = "C:\rocm\_rocm_sdk_devel"
$libs = "C:\rocm\_rocm_sdk_libraries"
$m2 = "C:\rocm\model\Qwen4-35B-A3B-UD-IQ2_XXS-00001-of-00002.gguf"
$env:PATH = "$devel\bin;$libs\bin;$core\bin;$core\lib\llvm\bin;$env:PATH"
$env:HIP_PATH = $core; $env:ROCM_PATH = $core

function Bench($label, $extra) {
  Get-Process -Name "llama-server" -EA SilentlyContinue | Stop-Process -Force
  Start-Sleep -Seconds 3
  $log = "C:\rocmtmp\mx-$label.log"
  $argv = @("-m",$m2,"--host","127.0.0.1","--port","8099","-c","8192","-fa","on","--jinja","-lm","mmap","-lzm","on","--no-warmup") + $extra
  $p = Start-Process -FilePath "$b\llama-server.exe" -ArgumentList $argv -PassThru -NoNewWindow -RedirectStandardOutput $log -RedirectStandardError "$log.err"
  $ok=$false
  for ($i=0; $i -lt 180; $i++) { Start-Sleep -Seconds 2; if($p.HasExited){break}; try { $null = Invoke-RestMethod "http://127.0.0.1:8099/health" -TimeoutSec 2; $ok=$true; break } catch {} }
  if (-not $ok) {
    "  【$label】失败"
    Get-Content "$log.err" -EA SilentlyContinue | Select-String -Pattern 'error|fail|out of memory' | Select-Object -First 1 | ForEach-Object { "    " + $_.Line.Trim() }
    Stop-Process -Id $p.Id -Force -EA SilentlyContinue
    return
  }
  $body = @{ messages=@(@{role='user';content='详细说明混合专家架构的原理、优缺点、应用场景和未来趋势。'}); max_tokens=500; temperature=0.7; stream=$false; min_p=0.01; reasoning_effort='low' } | ConvertTo-Json -Depth 6
  $best=0
  for ($r=1; $r -le 2; $r++) {
    $sw=[System.Diagnostics.Stopwatch]::StartNew()
    try { $resp = Invoke-RestMethod "http://127.0.0.1:8099/v1/chat/completions" -Method Post -Body $body -ContentType "application/json" -TimeoutSec 1200; $sw.Stop(); $s=[math]::Round($resp.usage.completion_tokens/$sw.Elapsed.TotalSeconds,2); if($s -gt $best){$best=$s} } catch {}
    try { Invoke-RestMethod "http://127.0.0.1:8099/slots/0?action=erase" -Method Post -TimeoutSec 5 | Out-Null } catch {}
  }
  "  【$label】$best tok/s"
  Stop-Process -Id $p.Id -Force -EA SilentlyContinue
  Start-Sleep -Seconds 2
}

"=== 手动指定专家缓存大小（cmoe + cache-mib）==="
# 少量层在CPU + 大缓存
Bench "cmoe-nc2-cache3000"  @("-ngl","999","-ncmoe","2","--moe-cache-mib","3000")
Bench "cmoe-nc2-cache4000"  @("-ngl","999","-ncmoe","2","--moe-cache-mib","4000")
Bench "全CPU+大缓存"         @("-ngl","999","-cmoe","--moe-cache-mib","4000")