import io, sys, json, re, time, requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PORT = "8099"

TESTS = [
    dict(id="M1", name="count1-1000", expect="272",
         q="从1到1000（含两端），含数字1的整数有几个？注意11只算一个。请给过程，最后一行严格写：答案=数字"),
    dict(id="M2", name="geometric", expect="2047/1024",
         q="计算 1 + 1/2 + 1/4 + 1/8 + ... + 1/1024 的精确值（用分数表示）。请给过程，最后一行严格写：答案=分数"),
    dict(id="M3", name="recurrence", expect="19",
         q="数列满足 a1=1, a2=3, 且 a_n = 2*a_{n-1} - a_{n-2} (n>=3)。求 a10。请给过程，最后一行严格写：答案=数字"),
    dict(id="M4", name="power", expect="4",
         q="计算 (2^10 + 2^10) / 2^9 的值。请给过程，最后一行严格写：答案=数字"),
    dict(id="M5", name="primes", expect="25",
         q="100 以内（含100）有多少个质数？请给过程，最后一行严格写：答案=数字"),
    dict(id="M6", name="det3x3", expect="41",
         q="计算矩阵 [[2,1,3],[0,4,5],[1,0,6]] 的行列式。请给过程，最后一行严格写：答案=数字"),
]


def extract_answer(text):
    m = re.findall(r"答案\s*[=:：]\s*([^\n。，,]+)", text)
    if not m:
        return None
    return m[-1].strip().rstrip("。，,.。").replace(" ", "")


def norm(s):
    if s is None:
        return None
    return s.strip().lower().replace(" ", "").rstrip("。，,.。")


def run_one(t):
    body = {
        "messages": [{"role": "user", "content": t["q"]}],
        "max_tokens": 3000,
        "temperature": 0.0,
        "stream": False,
        "min_p": 0.01,
        "reasoning_effort": "low",
    }
    t0 = time.perf_counter()
    try:
        r = requests.post(f"http://127.0.0.1:{PORT}/v1/chat/completions", json=body, timeout=1800)
        r.raise_for_status()
        d = r.json()
        elapsed = time.perf_counter() - t0
        text = d["choices"][0]["message"]["content"] or ""
        return dict(ok=norm(extract_answer(text)) == norm(t["expect"]),
                    ans=extract_answer(text), text=text, elapsed=elapsed,
                    ntok=d["usage"]["completion_tokens"])
    except Exception as e:
        return dict(ok=False, ans=None, text=f"ERR {e}", elapsed=0, ntok=0)


def main():
    results = []
    header = "%-4s %-12s %-12s %-6s %-6s %-6s %s" % ("id", "expect", "got", "res", "sec", "tok", "len")
    print(header)
    print("-" * 72)
    for t in TESTS:
        outs = []
        passes = 0
        for _ in range(3):
            r = run_one(t)
            outs.append(r)
            if r["ok"]:
                passes += 1
            try:
                requests.post(f"http://127.0.0.1:{PORT}/slots/0?action=erase", timeout=5)
            except Exception:
                pass
        best = next((o for o in outs if o["ok"]), outs[0])
        mark = "PASS" if passes == 3 else ("PART" if passes > 0 else "FAIL")
        print("%-4s %-12s %-12s %-6s %-6s %-6s %d" % (
            t["id"], t["expect"], str(best["ans"]), mark,
            "%.1f" % best["elapsed"], best["ntok"], len(outs[0]["text"])))
        results.append(dict(id=t["id"], name=t["name"], expect=t["expect"],
                            ans=best["ans"], passes=passes,
                            text=outs[0]["text"], elapsed=best["elapsed"], ntok=best["ntok"]))

    full = sum(1 for r in results if r["passes"] == 3)
    part = sum(1 for r in results if 0 < r["passes"] < 3)
    print("-" * 72)
    print("FULL 3/3: %d/%d   PARTIAL: %d" % (full, len(TESTS), part))
    with open(r"C:\rocmtmp\iq-result.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
