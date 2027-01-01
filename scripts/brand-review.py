#!/usr/bin/env python3
"""記事の「意義」を点検する（brand-writing スキルの C. 公開前の点検を、ローカル LLM に採点させる）。

使い方: python3 scripts/brand-review.py content/NN-slug.md [--json]
採点は 6 観点（共感・新規性・単純さ・署名・権威づけ・行動）を 1〜5 で。結果は候補であって合否ではない。
署名は docs/signature.md を読む（無ければ一般的な基準だけで採点）。ローカル LLM（local-llm）が無ければ終了コード 2。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIGNATURE = os.path.join(ROOT, "docs", "signature.md")
LOCAL_LLM = shutil.which("local-llm") or os.path.expanduser("~/.local/bin/local-llm")
ASPECTS = ["共感", "新規性", "単純さ", "署名", "権威づけ", "行動"]

SYSTEM = (
    "あなたは技術ブログの編集者です。記事を、初めて読む他人のつもりで 6 つの観点で採点し、弱い観点の直し方を具体的に書きます。"
    "観点: 共感（読者がすでに持つ問題か欲求に冒頭 3 行で触れているか）、新規性（皆が言っていることではないか。実測・失敗・反対意見があるか）、"
    "単純さ（核となる考えを 1 文で言えるか。削れる段落はないか）、署名（書き手の知的署名＝避けてほしい状態・繰り返し説明していること＝が文に現れているか）、"
    "権威づけ（体験・実測・作ったものが根拠になっているか）、行動（読み終えた人が次に何をするか分かるか）。"
    "各 1〜5 点。出力は JSON のみ: {\"core_idea\": \"記事の核となる考えを 1 文で\", \"scores\": {観点: 点}, "
    "\"fixes\": [{\"aspect\": 観点, \"where\": \"段落や見出し\", \"how\": \"具体的な直し方（書き換え例を 1 つ）\"}], \"keep\": [\"よくできている点（1〜2 個）\"]}。"
    "fixes は 3 点以下の観点だけ。煽りで共感を作る提案はしない。出典のない数字を足す提案はしない。"
)


def main(argv: list[str]) -> int:
    paths = [a for a in argv if not a.startswith("-")]
    if not paths:
        print(__doc__); return 2
    if not os.path.exists(LOCAL_LLM):
        print("brand-review: local-llm が見つかりません（~/.local/bin/local-llm）"); return 2
    signature = open(SIGNATURE, encoding="utf-8").read() if os.path.exists(SIGNATURE) else "（署名なし）"
    rc = 0
    for path in paths:
        text = open(path, encoding="utf-8").read()
        body = text.split("---", 2)[2] if text.startswith("---") else text
        user = f"## 書き手の知的署名\n{signature[:3000]}\n\n## 記事\n{body[:9000]}"
        try:
            proc = subprocess.run([LOCAL_LLM, "-s", SYSTEM, "--max", "1200", user], capture_output=True, text=True, timeout=int(os.environ.get("BRAND_REVIEW_TIMEOUT", "900")))
        except subprocess.TimeoutExpired:
            print(f"{path}: ローカル LLM が時間内に答えませんでした（GPU が他の処理で埋まっている可能性）。あとで再実行してください"); rc = 2; continue
        m = re.search(r"\{.*\}", proc.stdout, re.S)
        try:
            data = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            data = {}
        if not data:
            print(f"{path}: 採点を解釈できませんでした\n{proc.stdout[:400]}"); rc = 1; continue
        if "--json" in argv:
            print(json.dumps({"path": path, **data}, ensure_ascii=False, indent=1)); continue
        scores = data.get("scores", {})
        print(f"=== {path} ===")
        print(f"核となる考え: {data.get('core_idea', '')}")
        print("採点: " + " · ".join(f"{a} {scores.get(a, '?')}" for a in ASPECTS))
        for k in data.get("keep", [])[:2]:
            print(f"  ✓ {k}")
        for f in data.get("fixes", []):
            print(f"  → [{f.get('aspect')}] {f.get('where', '')}: {f.get('how', '')}")
        weak = [a for a in ASPECTS if isinstance(scores.get(a), (int, float)) and scores[a] <= 3]
        print("弱い観点: " + ("、".join(weak) if weak else "なし") + "（結果は候補。直すかは人が決める）")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
