"""MMLU-Pro 抽取评测 — 用官方题目在本机模型上跑

注意：官方榜是 5-shot CoT 设置。这里是 0-shot 直接回答，
      数值不能和官方分数直接比，只能横向比不同量化/模型。
"""
import sys, json, re, time, random
import pandas as pd
import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PORT = "8099"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 100      # 抽多少题
LABEL = sys.argv[2] if len(sys.argv) > 2 else "model"
SEED = 42
PARQUET = r"C:\rocmtmp\mmlu\mmlu_pro_test.parquet"

LETTERS = "ABCDEFGHIJ"

def build_prompt(row):
    q = str(row["question"])
    opts = list(row["options"])
    lines = [q, ""]
    for i, o in enumerate(opts):
        lines.append(f"{LETTERS[i]}. {o}")
    lines.append("")
    lines.append("请只回答一个正确选项的字母（A/B/C/D/E/F/G/H/I/J），不要解释。")
    lines.append("最后一行严格写：答案=X")
    return "\n".join(lines)

def extract(text):
    # 优先 "答案=X"
    m = re.findall(r"答案\s*[=:：]\s*([A-J])", text.upper())
    if m:
        return m[-1]
    # 退而求其次：文中最后一个单独的大写字母
    m2 = re.findall(r"\b([A-J])\b", text)
    if m2:
        return m2[-1]
    return None

def ask(prompt, max_tokens=1200):
    body = {
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": False,
        "min_p": 0.01,
        "reasoning_effort": "low",
    }
    try:
        r = requests.post(f"http://127.0.0.1:{PORT}/v1/chat/completions",
                          json=body, timeout=900)
        r.raise_for_status()
        d = r.json()
        txt = d["choices"][0]["message"]["content"] or ""
        return extract(txt), txt, d["usage"]["completion_tokens"]
    except Exception as e:
        return None, f"ERR {e}", 0

def main():
    df = pd.read_parquet(PARQUET)
    random.seed(SEED)
    idx = random.sample(range(len(df)), min(N, len(df)))
    sub = df.iloc[idx]

    total = 0
    correct = 0
    per_cat = {}
    t0 = time.time()
    fails = []

    print(f"评测 {LABEL}: {len(sub)} 题 (seed={SEED})")
    print("-" * 60)

    for n, (_, row) in enumerate(sub.iterrows(), 1):
        gt = LETTERS[int(row["answer_index"])]
        prompt = build_prompt(row)
        pred, raw, ntok = ask(prompt)
        ok = (pred == gt)
        total += 1
        if ok:
            correct += 1
        else:
            fails.append(dict(id=int(row["question_id"]), cat=row["category"],
                              gt=gt, pred=pred, ntok=ntok, raw=raw[:400]))
        cat = row["category"]
        a, b = per_cat.get(cat, (0, 0))
        per_cat[cat] = (a + (1 if ok else 0), b + 1)

        if n % 10 == 0 or n == len(sub):
            el = time.time() - t0
            print(f"  {n}/{len(sub)}  正确 {correct}/{total} ({correct/total*100:.1f}%)  "
                  f"耗时 {el/60:.1f}min  预计剩余 {el/n*(len(sub)-n)/60:.1f}min")
        try:
            requests.post(f"http://127.0.0.1:{PORT}/slots/0?action=erase", timeout=5)
        except Exception:
            pass

    acc = correct / total * 100 if total else 0
    print("-" * 60)
    print(f"最终: {correct}/{total} = {acc:.2f}%   (零样本，不可与官方 few-shot 直接比)")
    print()
    print("按学科:")
    for c, (a, b) in sorted(per_cat.items(), key=lambda x: -x[1][1]):
        print(f"  {c:<20} {a}/{b}  {a/b*100:.1f}%")

    out = dict(label=LABEL, n=total, correct=correct, acc=acc,
               per_cat={k: [v[0], v[1]] for k, v in per_cat.items()},
               fails=fails, seconds=time.time()-t0, seed=SEED)
    fn = rf"C:\rocmtmp\mmlu_{LABEL}.json"
    with open(fn, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"\n结果: {fn}")

if __name__ == "__main__":
    main()
