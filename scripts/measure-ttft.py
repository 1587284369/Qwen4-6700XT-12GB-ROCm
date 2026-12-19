# -*- coding: utf-8 -*-
"""精确测量 Strata/Qwen4 的 TTFT（首字落地时间）、decode tps、prefill tps。

用法: py measure-ttft.py <标签> <输入字符数>
流式请求，记录每个 chunk 的到达时间。
"""
import sys, json, time, urllib.request

ENDPOINT = "http://127.0.0.1:8080/v1/chat/completions"
MODEL = "qwen4-35b-a3b-compact"


def measure(label, n_chars, max_tokens=300):
    # 构造指定规模的输入
    filler = "这是一段用于填充的测试文本，内容本身没有意义，仅用于占据上下文长度。"
    body_text = (filler * (n_chars // len(filler) + 1))[:n_chars]
    prompt = f"请阅读下面的材料，然后用一句话总结它的主要内容。\n\n{body_text}\n\n请总结："

    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.3,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT, data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )

    t0 = time.perf_counter()
    ttft = None
    first_content = None
    chunks = 0
    usage = None
    text_parts = []

    with urllib.request.urlopen(req, timeout=3600) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data: "):
                continue
            payload = line[6:]
            if payload == "[DONE]":
                break
            try:
                j = json.loads(payload)
            except json.JSONDecodeError:
                continue
            chunks += 1
            if j.get("usage"):
                usage = j["usage"]
            ch = j.get("choices") or []
            if not ch:
                continue
            delta = ch[0].get("delta") or {}
            # 首字：任何非空 delta（含 reasoning_content）都算，但分两个指标记录
            if ttft is None and (delta.get("content") or delta.get("reasoning_content")):
                ttft = time.perf_counter() - t0
                first_kind = "content" if delta.get("content") else "reasoning"
            if delta.get("content"):
                text_parts.append(delta["content"])

    total = time.perf_counter() - t0
    prompt_tok = usage.get("prompt_tokens") if usage else None
    comp_tok = usage.get("completion_tokens") if usage else None
    reason_tok = (usage or {}).get("completion_tokens_details", {}).get("reasoning_tokens")

    result = {
        "label": label,
        "input_chars": n_chars,
        "prompt_tokens": prompt_tok,
        "completion_tokens": comp_tok,
        "reasoning_tokens": reason_tok,
        "ttft_s": round(ttft, 3) if ttft else None,
        "total_s": round(total, 2),
        "chunks": chunks,
    }
    # 纯 decode 速度 = (completion - 首字前的token) / (总时间 - ttft)
    if ttft and comp_tok and total > ttft:
        decode_span = total - ttft
        result["decode_tps"] = round(comp_tok / decode_span, 2)
        result["decode_span_s"] = round(decode_span, 2)
    if prompt_tok and ttft:
        result["prefill_tps"] = round(prompt_tok / ttft, 1)
    return result


def main():
    scenarios = [
        ("短 prompt", 100),
        ("中 prompt", 3000),
        ("长 prompt", 30000),
        ("超长 prompt", 150000),
    ]
    if len(sys.argv) > 1:
        only = sys.argv[1]
        scenarios = [s for s in scenarios if only in s[0]] or scenarios

    results = []
    for label, n in scenarios:
        print(f"\n=== {label} ({n} 字符) ===", flush=True)
        try:
            r = measure(label, n)
            results.append(r)
            print(json.dumps(r, ensure_ascii=False, indent=2), flush=True)
        except Exception as e:
            print(f"ERR: {e}", flush=True)

    print("\n\n=== 汇总 ===")
    print(f"{'场景':<14} {'prompt':>8} {'completion':>10} {'TTFT(s)':>9} {'总耗时(s)':>10} {'decode tps':>11} {'prefill tps':>12}")
    for r in results:
        print(f"{r['label']:<14} {str(r.get('prompt_tokens')):>8} {str(r.get('completion_tokens')):>10} "
              f"{str(r.get('ttft_s')):>9} {str(r.get('total_s')):>10} "
              f"{str(r.get('decode_tps')):>11} {str(r.get('prefill_tps')):>12}")

    with open("ttft-results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print("\n已写入 ttft-results.json")


if __name__ == "__main__":
    main()
