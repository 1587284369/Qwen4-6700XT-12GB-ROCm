# -*- coding: utf-8 -*-
"""区分「首个思考 token」与「首个正文 token」的落地时间，并对比 effort 设置。

用法: py measure-ttft2.py
"""
import json, time, urllib.request

ENDPOINT = "http://127.0.0.1:8080/v1/chat/completions"
MODEL = "qwen4-35b-a3b-compact"


def measure(label, prompt, effort=None, max_tokens=400):
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.3,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if effort is not None:
        body["reasoning_effort"] = effort

    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT, data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )

    t0 = time.perf_counter()
    t_first_reason = None
    t_first_content = None
    usage = None
    text = []

    with urllib.request.urlopen(req, timeout=3600) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data: "):
                continue
            p = line[6:]
            if p == "[DONE]":
                break
            try:
                j = json.loads(p)
            except json.JSONDecodeError:
                continue
            if j.get("usage"):
                usage = j["usage"]
            ch = j.get("choices") or []
            if not ch:
                continue
            d = ch[0].get("delta") or {}
            if t_first_reason is None and d.get("reasoning_content"):
                t_first_reason = time.perf_counter() - t0
            if t_first_content is None and d.get("content"):
                t_first_content = time.perf_counter() - t0
                text.append(d["content"])
            elif d.get("content"):
                text.append(d["content"])

    total = time.perf_counter() - t0
    u = usage or {}
    r = {
        "label": label,
        "effort": effort,
        "prompt_tokens": u.get("prompt_tokens"),
        "completion_tokens": u.get("completion_tokens"),
        "reasoning_tokens": u.get("completion_tokens_details", {}).get("reasoning_tokens"),
        "first_reasoning_s": round(t_first_reason, 3) if t_first_reason else None,
        "first_content_s": round(t_first_content, 3) if t_first_content else None,
        "total_s": round(total, 2),
        "content_preview": "".join(text)[:60],
    }
    return r


SHORT = "用一句话解释什么是哈希表。"
MID = "请用一句话总结这段材料的主题。" + "这是一段用于填充的测试文本，内容本身没有意义。" * 150

print("=" * 70)
print("测试 1：短 prompt，不同 effort")
print("=" * 70)
for effort in ["off", "low", "high"]:
    try:
        r = measure(f"短+{effort}", SHORT, effort=effort)
        print(json.dumps(r, ensure_ascii=False))
    except Exception as e:
        print(f"{effort}: ERR {e}")

print()
print("=" * 70)
print("测试 2：中 prompt (~1500 tok)，不同 effort")
print("=" * 70)
for effort in ["off", "high"]:
    try:
        r = measure(f"中+{effort}", MID, effort=effort)
        print(json.dumps(r, ensure_ascii=False))
    except Exception as e:
        print(f"{effort}: ERR {e}")
