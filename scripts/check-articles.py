#!/usr/bin/env python3
"""記事の front matter を検査する（自動生成の記事の検証に使う。依存なし）。

分岐元（origin/publish との merge-base）から追加・変更された content/*.md を対象に、
title / date / tags（tech か note を含む）/ draft があることを確かめる。tags は `[a, b]` と複数行リストの両方を読む。
比較元が取れないときは content/ 全体を対象にする。失敗は 1 で終了。
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REQUIRED_TAG = {"tech", "note"}


def changed_articles() -> list[Path]:
    for base in ("origin/publish", "publish"):
        p = subprocess.run(["git", "-c", "core.quotepath=false", "diff", "--name-only", "-z", "--diff-filter=AM", f"{base}...HEAD", "--", "content"],
                           capture_output=True, text=True)
        if p.returncode == 0:
            files = [Path(x) for x in p.stdout.split("\0") if x.endswith(".md")]
            # 未コミットの変更（worktree で検証するとき）も含める
            q = subprocess.run(["git", "-c", "core.quotepath=false", "status", "--porcelain", "-z", "--untracked-files=all", "--", "content"], capture_output=True, text=True)
            files += [Path(e[3:]) for e in q.stdout.split("\0") if e and e[3:].endswith(".md") and e[:2].strip() in ("A", "M", "??", "AM")]
            return sorted({f for f in files if f.name != "index.md"})
    return sorted(p for p in Path("content").glob("*.md") if p.name != "index.md")


def front_matter(text: str) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    fm, key = {}, None
    for line in m.group(1).splitlines():
        if re.match(r"^\s+-\s+", line) and key:           # 複数行リスト
            fm.setdefault(key, []).append(line.strip()[1:].strip().strip("\"'"))
            continue
        km = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not km:
            continue
        key, val = km.group(1), km.group(2).strip()
        if val.startswith("[") and val.endswith("]"):
            fm[key] = [v.strip().strip("\"'") for v in val[1:-1].split(",") if v.strip()]
        elif val == "":
            fm[key] = []
        else:
            fm[key] = val.strip("\"'")
    return fm


def check(path: Path) -> list[str]:
    problems = []
    text = path.read_text(encoding="utf-8")
    fm = front_matter(text)
    if not fm:
        return [f"{path}: front matter が無い"]
    for k in ("title", "date", "tags", "draft"):
        if k not in fm:
            problems.append(f"{path}: front matter に {k} が無い")
    tags = fm.get("tags") or []
    if isinstance(tags, str):
        tags = [tags]
    if not REQUIRED_TAG & {t.lower() for t in tags}:
        problems.append(f"{path}: tags に tech か note が無い（{tags}）")
    if "draft" in fm and str(fm["draft"]).lower() not in ("true", "false"):
        problems.append(f"{path}: draft は true か false")
    if not re.match(r"^\d{4}-\d{2}-\d{2}", str(fm.get("date", ""))):
        problems.append(f"{path}: date は YYYY-MM-DD")
    body = text[re.match(r"^---\n.*?\n---\n", text, re.S).end():]
    if re.search(r"^# ", body, re.M):
        problems.append(f"{path}: 本文に # 見出しがある（title が h1 なので ## から）")
    return problems


def main() -> int:
    files = changed_articles()
    problems = [p for f in files for p in check(f)]
    for p in problems:
        print(p)
    print(f"checked {len(files)} article(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
