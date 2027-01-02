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


TITLE_MAX = 30     # 題名の字数（目安 25）
BODY_MAX = 3000    # 本文の字数（空白・コード除く。目安 1,200〜2,500）
H2_MAX = 7         # ## 見出しの数（目安 4〜7）
PARA_MAX = 260     # 1 段落の字数（目安 200）


def _status_paths(raw: str) -> list[str]:
    """`git status --porcelain -z` を読む。改名（R / C）は「新パス NUL 旧パス」の順で 2 要素になるので旧パスを読み飛ばす。削除は対象外。"""
    out, parts, i = [], raw.split("\0"), 0
    while i < len(parts):
        e = parts[i]; i += 1
        if not e:
            continue
        code, path = e[:2], e[3:]
        if code[:1] in ("R", "C") or code[1:2] in ("R", "C"):
            i += 1                      # 旧パス
        if "D" in code:
            continue
        out.append(path)
    return out


def changed_articles() -> list[Path]:
    """分岐元（origin/publish）から追加・変更・改名された記事と、作業ツリーの未コミットの変更。存在するファイルだけ返す。"""
    files: list[Path] = []
    for base in ("origin/publish", "publish"):
        p = subprocess.run(["git", "-c", "core.quotepath=false", "diff", "--name-only", "-z", "--diff-filter=AMR", f"{base}...HEAD", "--", "content"],
                           capture_output=True, text=True)
        if p.returncode == 0:
            files = [Path(x) for x in p.stdout.split("\0") if x.endswith(".md")]
            q = subprocess.run(["git", "-c", "core.quotepath=false", "status", "--porcelain", "-z", "--untracked-files=all", "--", "content"], capture_output=True, text=True)
            files += [Path(x) for x in _status_paths(q.stdout) if x.endswith(".md")]
            break
    else:
        files = list(Path("content").glob("*.md"))
    return sorted({f for f in files if f.name != "index.md" and f.is_file()})


def _strip_comment(val: str) -> str:
    """値の行末コメント（` # …`）を除く。引用符の中の # は残す。"""
    quote = None
    for i, ch in enumerate(val):
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("\"", "\'"):
            quote = ch
        elif ch == "#" and (i == 0 or val[i - 1].isspace()):
            return val[:i].rstrip()
    return val


def front_matter(text: str) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    fm, key = {}, None
    for line in m.group(1).splitlines():
        if re.match(r"^\s*-\s+", line) and key:           # 複数行リスト（字下げなしも可）
            fm.setdefault(key, []).append(line.strip()[1:].strip().strip("\"'"))
            continue
        km = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not km:
            continue
        key, val = km.group(1), _strip_comment(km.group(2)).strip()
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
    title = fm.get("title")
    if title in (None, "", []) or not str(title).strip():   # `title:` だけ（値なし）も空
        problems.append(f"{path}: title が空")
    body = text[re.match(r"^---\n.*?\n---\n", text, re.S).end():]
    if re.search(r"^# ", _without_code_blocks(body), re.M):   # コードブロック内の # コメントは見出しではない
        problems.append(f"{path}: 本文に # 見出しがある（title が h1 なので ## から）")
    # 読みやすさ（2027-01-02: 題名が長い・文字が多い・構成が追いにくい、という指摘から）
    if title and len(str(title)) > TITLE_MAX:
        problems.append(f"{path}: title が {len(str(title))} 字（上限 {TITLE_MAX} 字。主張を 1 つに絞る）")
    plain = _without_code_blocks(body)
    URL = r"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'*+,;=%]+"   # ASCII の URL 文字だけ（直後の日本語を巻き込まない）
    prose = re.sub(URL + r"|^\|.*$|[|*_`>#-]", "", plain, flags=re.M)   # URL・表・記号を除いた本文の字数
    chars = len(re.sub(r"\s", "", prose))
    if chars > BODY_MAX:
        problems.append(f"{path}: 本文が {chars} 字（上限 {BODY_MAX} 字。2 本に分けるか削る）")
    h2 = len(re.findall(r"^## ", plain, re.M))
    if h2 > H2_MAX:
        problems.append(f"{path}: ## 見出しが {h2} 個（上限 {H2_MAX}。構成をまとめる）")
    no_heads = re.sub(r"^#{1,6} .*$", "", plain, flags=re.M)   # 見出し直後に空行が無くても、本文だけを段落として数える
    for para in re.split(r"\n\s*\n", no_heads):
        t = re.sub(URL, "", para).strip()   # 長いリンクで段落の字数が膨らまないように
        if not t or re.match(r"^(#|\||- |\* |>|!\[|\d+\. )", t):   # 見出し・表・箇条書き・引用・画像は段落として数えない（太字やリンクで始まる段落は数える）
            continue
        if len(t) > PARA_MAX:
            problems.append(f"{path}: {len(t)} 字の段落がある（上限 {PARA_MAX} 字。3 文以内に分ける）: {t[:30]}…")
            break
    if re.search(r"^\*\*\d+\.", plain, re.M):
        problems.append(f"{path}: 太字の番号ラベル（**1. 〜**）で段落を始めている（### の小見出しにする）")
    return problems


def _without_code_blocks(body: str) -> str:
    """フェンスコードブロック（``` と ~~~）の中身を除く。"""
    out, fence = [], None
    for line in body.splitlines():
        m = re.match(r"^\s*(```+|~~~+)", line)
        if m:
            if fence is None:
                fence = m.group(1)[0]
            elif line.strip().startswith(fence):
                fence = None
            continue
        if fence is None:
            out.append(line)
    return "\n".join(out)


SELF_TEST = """---
title: 記事タイトル
date: 2026-12-31
tags: [tech]          # tech / note のどちらかを必ず含める
draft: false          # true のときは公開ビルドに含まれない
---

## 見出し
本文
"""


def self_test() -> int:
    """依存なしの自己テスト（python3 scripts/check-articles.py --self-test）。"""
    import tempfile
    fails = []
    fm = front_matter(SELF_TEST)
    fails += [] if fm.get("tags") == ["tech"] and fm.get("draft") == "false" else [f"ひな形の解析: {fm}"]
    fm2 = front_matter("---\ntitle: 'a # b'\ndate: 2026-01-01\ntags:\n  - note\n  - go\ndraft: true\n---\n")
    fails += [] if fm2.get("title") == "a # b" and fm2.get("tags") == ["note", "go"] else [f"引用符内の # と複数行 tags: {fm2}"]
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.md"; p.write_text(SELF_TEST, encoding="utf-8")
        fails += [] if check(p) == [] else [f"ひな形が不合格: {check(p)}"]
        p.write_text(SELF_TEST.replace("tags: [tech]", "tags: [hobby]").replace("## 見出し", "# 見出し"), encoding="utf-8")
        fails += [] if len(check(p)) == 2 else [f"tags と # 見出しの検出: {check(p)}"]
    fails += [] if _status_paths("R  content/new.md\0content/old.md\0 M content/a.md\0D  content/gone.md\0") == ["content/new.md", "content/a.md"] else ["status の改名・削除の扱い"]
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "c.md"
        p.write_text(SELF_TEST + "\n```bash\n# これはコメント\necho hi\n```\n\n~~~\n# これもコメント\n~~~\n", encoding="utf-8")
        fails += [] if check(p) == [] else [f"コードブロック内の # を見出し扱い: {check(p)}"]
        p.write_text(SELF_TEST + "\n# 本当の見出し\n", encoding="utf-8")
        fails += [] if any("# 見出し" in x for x in check(p)) else ["コード外の # 見出しを見逃し"]
        p.write_text("---\ntitle:\ndate: 2026-01-01\ntags:\n- note\ndraft: false\n---\n本文\n", encoding="utf-8")
        r = check(p)
        fails += [] if any("title が空" in x for x in r) and not any("tags に" in x for x in r) else [f"空 title と字下げなしリスト: {r}"]
    for f in fails:
        print("SELF-TEST FAIL:", f)
    import tempfile
    from pathlib import Path as _P
    with tempfile.TemporaryDirectory() as tmp:
        def art(title="題名", body="本文\n"):
            q = _P(tmp) / "content" / "99-x.md"; q.parent.mkdir(exist_ok=True)
            q.write_text(f"---\ntitle: {title}\ndate: 2026-01-01\ntags: [note]\ndraft: false\n---\n{body}", encoding="utf-8"); return check(q)
        fails += [] if not art("あ" * TITLE_MAX) and any("title が" in x for x in art("あ" * (TITLE_MAX + 1))) else ["題名の上限（ちょうどは通り、超過は止まる）"]
        short = ("あ" * 200 + "\n\n") * (BODY_MAX // 200)   # 段落の上限に掛からない短い段落の並びで、本文の字数だけを試す
        fails += [] if not art(body=short) and any("本文が" in x for x in art(body=short + "あ\n")) else ["本文の上限"]
        fails += [] if not any("本文が" in x for x in art(body="https://example.com/" + "x" * BODY_MAX + "\n")) else ["URL は本文の字数に入れない"]
        fails += [] if not art(body="".join(f"## h{i}\n\n文\n\n" for i in range(H2_MAX))) and any("## 見出しが" in x for x in art(body="".join(f"## h{i}\n\n文\n\n" for i in range(H2_MAX + 1)))) else ["見出し数の上限"]
        fails += [] if not art(body="あ" * PARA_MAX + "\n") and any("段落がある" in x for x in art(body="あ" * (PARA_MAX + 1) + "\n")) else ["段落の上限"]
        fails += [] if any("段落がある" in x for x in art(body="**強調**" + "あ" * PARA_MAX + "\n")) and not any("段落がある" in x for x in art(body="- " + "あ" * (PARA_MAX + 1) + "\n")) else ["太字で始まる段落は数え、箇条書きは数えない"]
        fails += [] if any("太字の番号ラベル" in x for x in art(body="**1. 一つ目** 本文\n")) else ["太字の番号ラベルの検出"]
        linked = ("[x](https://a.example/p)" + "あ" * 200 + "\n\n") * (BODY_MAX // 200) + "あ\n"
        fails += [] if any("本文が" in x for x in art(body=linked)) else ["リンク直後の日本語も本文の字数に入れる"]
        fails += [] if any("段落がある" in x for x in art(body="## 見出し\n" + "あ" * (PARA_MAX + 1) + "\n")) else ["見出し直後に空行なしの長い段落も止める"]
        fails += [] if not any("段落がある" in x for x in art(body="https://example.com/" + "x" * 300 + " 短い文\n")) else ["URL は段落の字数に入れない"]
    for f in fails:
        print("  -", f)
    print("self-test:", "ok" if not fails else f"{len(fails)} failure(s)")
    return 1 if fails else 0


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    files = changed_articles()
    problems = [p for f in files for p in check(f)]
    for p in problems:
        print(p)
    print(f"checked {len(files)} article(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
