#!/usr/bin/env python3
"""記事の文体を 2 つのスキルの検査で点検する（yomiyasu の lint と unslop-ai-text の check_text）。

対象: 引数のファイル。無ければ分岐元（origin/publish、無ければ HEAD~1）から追加・変更された content/*.md。
合否: yomiyasu の error（太字が表示されない書き方など）と、unslop の「直す」が 1 件でもあれば終了コード 1。
      yomiyasu の warn / info と unslop の「確認」は見直し候補として出すだけ（合否に使わない）。
スキル本体は .agents/skills/ にある（npx skills add で入れたもの）。無ければその検査は飛ばして知らせる。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YOMIYASU = os.path.join(ROOT, ".agents", "skills", "yomiyasu", "scripts", "yomiyasu_lint.py")
UNSLOP = os.path.join(ROOT, ".agents", "skills", "unslop-ai-text", "scripts", "check_text.py")


def changed_articles() -> list[str]:
    for base in ("origin/publish", "HEAD~1"):
        p = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AM", f"{base}...HEAD", "--", "content"], cwd=ROOT, capture_output=True, text=True)
        if p.returncode == 0:
            files = [f for f in p.stdout.split() if f.endswith(".md") and os.path.basename(f) != "index.md"]
            if files or base == "HEAD~1":
                return files
    return []


def run(cmd: list[str]) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main(argv: list[str]) -> int:
    files = [a for a in argv if not a.startswith("-")] or changed_articles()
    if not files:
        print("check-style: 対象の記事がありません")
        return 0
    failed = False
    for f in files:
        print(f"=== {f} ===")
        if os.path.exists(YOMIYASU):
            rc, out = run([sys.executable, YOMIYASU, f, "--doc-type", "article", "--fail-on", "error"])
            print(out.rstrip())
            if rc == 1:
                print("check-style: yomiyasu の error があります（太字の書き方など）"); failed = True
            elif rc not in (0,):
                print(f"check-style: yomiyasu が異常終了（{rc}）。検査は飛ばします")
        else:
            print("check-style: yomiyasu が見つかりません（.agents/skills/yomiyasu）。`npx skills add nanaism/yomiyasu` で入れてください")
        if os.path.exists(UNSLOP):
            rc, out = run([sys.executable, UNSLOP, f])
            print(out.rstrip())
            fix = len(re.findall(r"\[直す\]", out))
            if fix:
                print(f"check-style: unslop-ai-text の「直す」が {fix} 件あります。直してから PR にしてください"); failed = True
        else:
            print("check-style: unslop-ai-text が見つかりません（.agents/skills/unslop-ai-text）。`npx skills add minorun365/unslop-ai-text` で入れてください")
    if failed:
        return 1
    print("check-style: OK（見直し候補は上の出力を見て判断してください）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
