"""1% low tps 测量：流式请求，记录每个 token 到达时刻，算延迟分布。

用法: python measure_1pct_low.py <port> <label> [effort]
输出: 均值 tps / P1(1% low) / P5 / 最大停顿
"""
import sys, time, json, statistics
import requests

def measure(port, label, effort="low", n_tokens=600, runs=3):
    url = f"http://127.0.0.1:{port}/v1/chat/completions"
    prompt = "详细解释混合专家(MoE)架构的原理、优缺点和典型应用场景。"
    body = {
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": n_tokens,
        "temperature": 0.7,
        "stream": True,
        "min_p": 0.01,
    }
    if effort == "off":
        body["chat_template_kwargs"] = {"enable_thinking": False}
    else:
        body["reasoning_effort"] = effort

    all_gaps = []
    all_tps = []
    warm = None

    for r in range(runs):
        gaps = []
        n = 0
        t0 = time.perf_counter()
        last = t0
        try:
            with requests.post(url, json=body, stream=True, timeout=1800) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines(decode_unicode=True):
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                    except Exception:
                        continue
                    ch = obj.get("choices") or []
                    if not ch:
                        continue
                    delta = ch[0].get("delta") or {}
                    # 只有真正产出文本/reasoning 才算一个 token
                    txt = delta.get("content") or delta.get("reasoning_content") or delta.get("reasoning")
                    if txt:
                        now = time.perf_counter()
                        if n > 0:
                            gaps.append(now - last)
                        last = now
                        n += 1
        except Exception as e:
            print(f"  [{label}] run{r+1} 失败: {e}")
            continue
        total = time.perf_counter() - t0
        if n < 10:
            print(f"  [{label}] run{r+1} token 太少 ({n})，跳过")
            continue
        tps = n / total
        # 去掉第一个 gap（首 token 的 prefill 时间）
        steady = gaps[1:] if len(gaps) > 1 else gaps
        all_gaps.extend(steady)
        all_tps.append(tps)
        if warm is None:
            warm = (n, total, tps)

    if not all_gaps:
        print(f"[{label}] 无有效数据")
        return

    # 每个 token 的瞬时 tps = 1/gap
    inst_tps = sorted([1.0 / g for g in all_gaps if g > 0])
    n = len(inst_tps)
    p1  = inst_tps[max(0, int(n * 0.01) - 1)]
    p5  = inst_tps[max(0, int(n * 0.05) - 1)]
    p50 = inst_tps[n // 2]
    worst_gap = max(all_gaps)
    avg_tps = statistics.mean(all_tps) if all_tps else 0

    print(f"\n===== {label} (effort={effort}) =====")
    print(f"  样本 token 间延迟: {n} 个（{runs} 轮累计）")
    print(f"  平均 tps      : {avg_tps:.2f}")
    print(f"  P50 瞬时 tps  : {p50:.2f}")
    print(f"  P5  瞬时 tps  : {p5:.2f}")
    print(f"  P1 (1% low)   : {p1:.2f}   ← 卡顿指标")
    print(f"  最长单 token 停顿: {worst_gap*1000:.0f} ms")
    return {"label": label, "effort": effort, "avg": avg_tps, "p1": p1, "p5": p5, "p50": p50, "worst_ms": worst_gap*1000}

if __name__ == "__main__":
    port = sys.argv[1] if len(sys.argv) > 1 else "8099"
    label = sys.argv[2] if len(sys.argv) > 2 else "test"
    effort = sys.argv[3] if len(sys.argv) > 3 else "low"
    measure(port, label, effort)
