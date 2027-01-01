#!/usr/bin/env python3
"""記事の文体を 2 つのスキルの検査で点検する（yomiyasu の lint と unslop-ai-text の check_text）。

対象: 引数のファイル。無ければ「分岐元（origin/publish）からの差分」に、作業ツリーの未コミット・ステージ済み・未追跡の content/*.md を足したもの
      （パイプラインの検証はコミット前に走るので、作業ツリーを見ないと新しい記事が検査されない）。
合否: yomiyasu の error（太字が表示されない書き方など）と、unslop の「直す」が 1 件でもあれば終了コード 1。
      検査が実行できなかった（スクリプトが無い、異常終了、ファイルが無い）ときも 1（通ったことにしない）。
      yomiyasu の warn / info と unslop の「確認」は見直し候補として出すだけ。
自己テスト: --self-test（一時リポジトリに未コミットの記事を置き、検出されることを確かめる）。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile

ROOT = os.environ.get("CHECK_STYLE_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YOMIYASU = os.path.join(ROOT, ".agents", "skills", "yomiyasu", "scripts", "yomiyasu_lint.py")
UNSLOP = os.path.join(ROOT, ".agents", "skills", "unslop-ai-text", "scripts", "check_text.py")


def _git(*args: str) -> tuple[int, str]:
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return p.returncode, p.stdout


def _is_article(f: str) -> bool:
    return f.startswith("content/") and f.endswith(".md") and os.path.basename(f) != "index.md"


def changed_articles() -> list[str]:
    """分岐元からのコミット済み差分 + 作業ツリー（未コミット・ステージ済み・未追跡）。"""
    files: list[str] = []
    rc, out = _git("rev-parse", "--verify", "-q", "origin/publish")
    if rc == 0:
        rc2, out2 = _git("diff", "--name-only", "--diff-filter=AM", "origin/publish...HEAD", "--", "content")
        if rc2 == 0:
            files += out2.split()
    for args in (("diff", "--name-only", "--diff-filter=AM", "--", "content"),
                 ("diff", "--name-only", "--cached", "--diff-filter=AM", "--", "content"),
                 ("ls-files", "--others", "--exclude-standard", "--", "content")):
        rc3, out3 = _git(*args)
        if rc3 == 0:
            files += out3.split()
    seen: list[str] = []
    for f in files:
        if _is_article(f) and f not in seen and os.path.exists(os.path.join(ROOT, f)):
            seen.append(f)
    return seen


def run(cmd: list[str]) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def check_one(f: str) -> bool:
    """1 記事を検査。通れば True。"""
    ok = True
    print(f"=== {f} ===")
    if not os.path.exists(os.path.join(ROOT, f)):
        print("check-style: ファイルがありません"); return False
    if os.path.exists(YOMIYASU):
        rc, out = run([sys.executable, YOMIYASU, f, "--doc-type", "article", "--fail-on", "error"])
        print(out.rstrip())
        if rc == 1:
            print("check-style: yomiyasu の error があります（太字の書き方など）"); ok = False
        elif rc != 0:
            print(f"check-style: yomiyasu が異常終了（{rc}）。検査できなかったので不合格にします"); ok = False
    else:
        print("check-style: yomiyasu が見つかりません（.agents/skills/yomiyasu）。`npx skills add nanaism/yomiyasu` で入れてください"); ok = False
    if os.path.exists(UNSLOP):
        rc, out = run([sys.executable, UNSLOP, f])
        print(out.rstrip())
        fix = len(re.findall(r"\[直す\]", out))
        if fix:
            print(f"check-style: unslop-ai-text の「直す」が {fix} 件あります。直してから PR にしてください"); ok = False
        elif rc not in (0, 1) or (rc == 1 and not re.search(r"直す \d+件", out)):
            print(f"check-style: unslop-ai-text が異常終了（{rc}）。検査できなかったので不合格にします"); ok = False
    else:
        print("check-style: unslop-ai-text が見つかりません（.agents/skills/unslop-ai-text）。`npx skills add minorun365/unslop-ai-text` で入れてください"); ok = False
    return ok


def self_test() -> int:
    """一時リポジトリに、未コミットの記事（ダッシュと比喩入り）を置いて検出されることを確かめる。"""
    global ROOT, YOMIYASU, UNSLOP
    skills_src = os.path.join(ROOT, ".agents")
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["git", "init", "-q", d], check=True)
        subprocess.run(["git", "-C", d, "config", "user.email", "t@t"], check=True); subprocess.run(["git", "-C", d, "config", "user.name", "t"], check=True)
        os.makedirs(os.path.join(d, "content")); open(os.path.join(d, "content", "index.md"), "w").write("# index\n")
        subprocess.run(["git", "-C", d, "add", "-A"], check=True); subprocess.run(["git", "-C", d, "commit", "-qm", "init"], check=True)
        subprocess.run(["git", "-C", d, "branch", "-M", "publish"], check=True)
        subprocess.run(["git", "-C", d, "update-ref", "refs/remotes/origin/publish", "HEAD"], check=True)
        os.symlink(skills_src, os.path.join(d, ".agents"))
        open(os.path.join(d, "content", "99-test.md"), "w").write("---\ntitle: t\ndate: 2027-01-01\ntags: [tech]\ndraft: false\n---\nこの設定は開発に効く — とても。\n\n## 見出し\n\n本文。\n")
        old = (ROOT, YOMIYASU, UNSLOP)
        ROOT = d
        YOMIYASU = os.path.join(ROOT, ".agents", "skills", "yomiyasu", "scripts", "yomiyasu_lint.py")
        UNSLOP = os.path.join(ROOT, ".agents", "skills", "unslop-ai-text", "scripts", "check_text.py")
        try:
            found = changed_articles()
            assert found == ["content/99-test.md"], f"未コミットの記事が対象に入らない: {found}"
            assert not check_one("content/99-test.md"), "ダッシュと比喩のある記事が通ってしまう"
            subprocess.run(["git", "-C", d, "add", "-A"], check=True)
            assert changed_articles() == ["content/99-test.md"], "ステージ済みの記事が対象に入らない"
            subprocess.run(["git", "-C", d, "commit", "-qm", "article"], check=True)
            assert changed_articles() == ["content/99-test.md"], "コミット済みの記事が対象に入らない"
        finally:
            ROOT, YOMIYASU, UNSLOP = old
    print("check-style self-test: OK")
    return 0


def main(argv: list[str]) -> int:
    if "--self-test" in argv:
        return self_test()
    files = [a for a in argv if not a.startswith("-")] or changed_articles()
    if not files:
        print("check-style: 対象の記事がありません（分岐元からの差分と作業ツリーに content/*.md の追加・変更なし）")
        return 0
    results = [check_one(f) for f in files]
    if not all(results):
        return 1
    print("check-style: OK（見直し候補は上の出力を見て判断してください）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
