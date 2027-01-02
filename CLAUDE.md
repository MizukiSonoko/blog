# Mizuki Memo（blog.mizuki.io）

Quartz 4 で静的生成する個人ブログ。`publish` ブランチへの push が GitHub Pages へのデプロイ（＝公開）になる。
記事は `content/` 直下の Markdown。`npx quartz build` で `public/` に生成される（`public/` はコミットしない）。

## 記事の書き方（自動生成・手書き共通）

- ファイル名: `content/NN-slug.md`（NN は 2 桁の連番、slug は英小文字とハイフン）。既存の番号は変えない
- front matter（必須）:
  ```yaml
  ---
  title: 記事タイトル
  date: 2026-12-31
  tags: [tech]          # tech / note のどちらかを必ず含める。他に go, python, ai など
  draft: false          # true のときは公開ビルドに含まれない
  ---
  ```
- 言語: 日本語（既存記事に英語のものもあるが、新規は日本語）。見出しは `##` から始め、`#` は使わない（title が h1）
- タイトル: 25 字以内を目安（上限 30 字。`check-articles.py` が止める）。主張か変化を 1 つだけ。「〜について」「〜の設計と分かったこと」のような説明の連結は避ける
- 長さ: 1,200〜2,500 字（上限 3,000 字。超えたら 2 本に分ける）。冒頭 3 行で「何が問題で、何をしたか」を言い切る
- 構成: 問題 → 変えたこと → 仕組み（3 点まで）→ 分かったこと → 次にやること。`##` の見出しは 4〜7 個、見出しは「何が書いてあるか」が分かる短い文
- 読みやすさ: 1 段落は 3 文・200 字以内。箇条書きは 3〜5 項目。比較や対応関係は表を 1 つ使う。太字のラベル（**1. 〜**）で段落を始めない（小見出し `###` にする）
- 論理: 1 見出し 1 主張。主張 → 理由 → 例の順。読者が「で、どうすれば」とならないよう、最後は具体の行動か次の一手で閉じる
- 事実と出典: 出典のない数字・固有名詞の断定は書かない。参照したものは末尾の「参考」にリンクで残す。推測は推測と書く
- 書かないこと: 個人情報、社内固有の情報（顧客名、未公開の数値）、他人の文章の転載
- 公開の流れ: PR → レビュー（ゲート） → Slack で承認 → `publish` にマージ → 自動デプロイ。承認前に `draft: true` のまま置くのは可

## 意義の点検（書く前と、推敲の前に）

文体の検査では「読んだ人に何が残るか」は見られない。`brand-writing` スキル（`.agents/skills/brand-writing/SKILL.md`）の手順で、
書く前に核となる考えを 1 文に絞り、`docs/signature.md`（知的署名。人が確定する）のレンズで角度と根拠（体験・実測・作ったもの）を決める。
下書きができたら `python3 scripts/brand-review.py content/NN-slug.md` で 6 観点（共感・新規性・単純さ・署名・権威づけ・行動）を採点し、3 点以下の観点を直してから文体の推敲に進む。結果は候補であって合否ではない。

## 文体の推敲（記事を書いたら必ず）

AI が書いた日本語の癖（比喩の動詞、間を作るだけの読点、太字のラベル、「AではなくB」、段落末の言い直し、ダッシュ）を取る。
2 つのスキルが `.agents/skills/` に入っている（`npx skills add nanaism/yomiyasu` / `npx skills add minorun365/unslop-ai-text`。Claude Code からは `.claude/skills/` のリンクで見える）。

1. `yomiyasu` で推敲する（Claude Code なら「content/NN-slug.md を yomiyasu で推敲して」。意味・条件・数値は変えない）
2. `python3 scripts/check-style.py content/NN-slug.md` を実行し、「直す」を 0 件にする。「確認」は読んで判断する（直すか、理由があれば残す）
3. 直した後は頭から通して読み、初めて読む人が一度で分からない文を直す

`unslop-ai-text` の SKILL.md にある Gemini（ブラウザ操作）での見比べは、このリポジトリでは飛ばす（手順 3 を省き、検査と照合と自分の推敲だけを使う）。公開前の文章を外部に送らないため。使いたいときは人が明示的に頼む。

## 検証

- `npx quartz build` が通ること（front matter の崩れなど、生成が止まる問題はここで落ちる。リンク切れは落ちない）
- `python3 scripts/check-style.py` が通ること（追加・変更した記事に yomiyasu の error と unslop の「直す」が無いこと。warn / 確認は候補）
- `python3 scripts/check-articles.py` が通ること（分岐元から追加・変更した記事の front matter: title / date / tags に tech か note / draft、本文に `#` 見出しが無いこと。`--self-test` で自己テスト）

## 触らないもの

- `quartz/` 配下（Quartz 本体。更新は `npx quartz update` で upstream から取り込む）
- `quartz.config.ts` / `quartz.layout.ts`（サイト設定。変えるときは人が判断）
