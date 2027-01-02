---
title: 金利最適化のインシデント対応ルールのコード化と検証。「防止」は実は「上限」だった
date: 2027-01-02
tags: [tech, agent]
draft: false
---
「コード化された？」と聞いて「イエス」が返っても、問いの前提が実装と合っていなければ安心できない。金利最適化の仕組みに運用ルールをコード化したい人、エージェントに「コード化された？」を検証させたい人向けの記事です。cowbot リポジトリのレンディング経路のインシデント対応ルールについて、リサーチ #7 の検証結果を報告します。3 つのルールが実際にどこに、どうコード化されているか、検証の問いが実装からどこまでずれていたかが分かります。

「前提がコードと合わないまま実装する」「イエス／ノーの答えで検証を終える」の 2 つの落とし穴を避けられます。

## 結論

Issue の 2 つの問いは厳密にはどちらも「イエス」ではありませんでした。コードは設計どおりですが、Issue の前提と実装場所がずれています。

1 つ目の問いは「`allocation.ts` は除外バネーユ（高利用率の市場）への移動を防止しているか」。答えは「防止」ではなく「上限設定」です。利用率 90% 超の市場は core にせず、satellite は組入 30% と引出可能額の 1% の小さい方に上限を置いています。

2 つ目の問いは「`guards.ts` の利用率・インシデント判定ロジックは `compare.ts` と一貫しているか」。答えは、前提自体が成り立ちません。`guards.ts` には利用率ロジックがなく、利用率ロジックは `lending/types.ts`・`allocation.ts`・`rebalance.ts` に、インシデント判定は DEX 向けに `analysis/venueHealth.ts` と `guards.ts`（見積り乖離検知のみ）にあります。

レンディング経路のインシデント対応は 3 ルールとしてコード化されています。各ルールとその実装場所は次の節で扱います。

インシデント市場には「上限付きで」資金が入りえます。「除外バネーユ」という完全な除外機構は DEX スワップ経路だけに存在し、レンディング経路は経由しません。

今回特定した具体的な不整合は 1 点です。`rebalance.ts:182` の緊急判定が `utilization >= 90` をハードコードしており、定数 `HIGH_UTILIZATION_THRESHOLD`（`types.ts:76`、値は 90）を使っていないことです。

## Issue の 2 つの問いと MAMO の教訓

検証の対象は cowbot リポジトリの Issue の 2 つの問いです。1 つ目は「`allocation.ts` は除外バネーユへの移動を防止しているか」。2 つ目は「`guards.ts` の利用率・インシデント判定ロジックは `compare.ts` と一貫しているか」。

Issue の背景は MAMO の教訓として 3 件を挙げています。Moonwell の 2026-08 における利用率 93.5%・APR 32.72%、ParaSwap の往復不整合、LUSD の乖離 117bps が往復コスト 139bps に届かない件です。

3 件ともコードやテストに固定されています。ただし「MAMO」という文字はリポジトリ内（src・docs の全文検索）に一度も出ず、これらが MAMO のどのインシデントに由来するかの対応関係は未確認です。

リポジトリの remote は Web から 404（非公開の可能性）です。検証はローカルクローンの HEAD `9a8f4015af6f` 時点で行い、本文の行番号はこのコミットを指します。

## 「防止」は「上限」だった

このリポジトリには Moonwell 市場の実測（2026-08、利用率 93.5%、APR 32.72%。`types.ts:49-52` の注記）に対する挙動をテストが固定しています。

利用率 93.2% の市場には \$500 のうち \$150（30%）だけ satellite として入り、残りは流動的な市場へ core として回る（`allocation.test.ts:50-69`）。引出可能額 \$1,000 の市場には 1% 上限で \$10 までです（`allocation.test.ts:71-87`）。「利用率が不明な市場は core 候補から外さない」という設計判断もテスト化されています（`allocation.test.ts:105-119`）。

これらのテストが固定しているのがレンディング経路の 3 ルールです。

- 利用率 90% 以上の市場は core に適格にならない（`allocation.ts:58-67,103-108`）。利用率が不明なら「逼迫」と扱わない（`allocation.ts:61-64`）
- satellite は min(組入 30%, 引出可能額の 1%) に制限される（`allocation.ts:128-157`）。引出可能額の 1% 上限が実効的な制約（`allocation.ts:16-19`）
- 利用率 90% 以上なら最短保有 48 時間が免除されて緊急引き出しに回る（`rebalance.ts:174-185`）

つまりインシデント市場には、上限付きで資金が入りえます。安全な市場がゼロなら、超過分は未配分で留まる（`allocation.ts:161-175`）だけです。`planAllocation` 関数は除外リストもインシデントフラグも持たず、`rates` 配列の APR と利用率だけで判断します（`allocation.ts:84-105`）。

完全な除外機構（`venuesToExclude`）は DEX スワップ経路だけにあります。swap 実行・レバレッジの開閉などの実行系コマンドは strict=true で、往復整合性が判定不能な venue も除外します（`cli.ts:389,713,809`、`venueHealth.ts:114-127`）。peg 取引の計画表示では不整合 venue のみ除外します（`cli.ts:286`）。

除外された venue は見積りを収集する前のアダプタフィルタで落ちます（`bestExecution.ts:121-124`）。レンディング経路は PROTOCOLS 4 市場への直接コントラクト呼び出しなので、この機構は適用されません。

## 利用率ロジックは guards.ts に無かった

`guards.ts` は DEX スワップの執行時にリスクを検査するコンポーネントです。token allowlist、スリッページ、取引額上限、見積り鮮度、ガス控除後手取り、venue 乖離（既定 500bps）を調べて、利用率ロジックは含まれていません（`guards.ts:54-104,21-27`）。

このファイルのインシデント検知は 1 つの検査に限られています。最良の見積りが他 venue から 500bps 超乖離したら、壊れたレスポンスと疑う検査です（`guards.ts:110-128`）。`venueHealth.ts` の往復整合性検査と同系統の DEX 健全性判定で、スワップのプランナーでは除外フィルタの後に `assertRiskOk` として適用されます。先に除外して、後に検証する（`planner.ts:65-91`）。この DEX 経路は整合しています。

`compare.ts` の `evaluateMove` は利用率を一切考慮せず、移動先候補は最高 APR の `rates[0]` です（`compare.ts:76`）。README は「流動性を判断に組み込んでいない（警告の表示のみ）…一律に止めるのは過剰と判断した」と明記しており、意図的な設計です（`README.md:149-151`）。

両者の一貫性は `rebalance.ts` 経由で間接的に成立します。利用率を認識した `planAllocation` が預け入れ先を決め（`rebalance.ts:145-155`）、`evaluateMove` は「既存建玉を引き出す価値があるか」の判断にのみ使われる（`rebalance.ts:187-194`）。「移動先」が流動性感知で「引き出しタイミング」がコスト感知という分担なので、矛盾しません。

レンディング経路の執行チェックは `guards.ts` ではなく `autoPolicy`（プロトコル許可リスト、1 取引 \$2,000・24 時間 12 回・7 日 \$7,500、クールダウン 60 分、kill switch ファイル）です（`autoPolicy.ts:45-64,200-273`）。

## 実装は実際にどこにあったか

`allocation.ts`・`guards.ts`・`compare.ts` の 3 ファイルは互相に import していません。前者 2 つは `@/lending/types` のみを、`guards.ts` は `@/core/*` のみを import します。実際の統合ハブは、レンディングなら `src/lending/rebalance.ts`、DEX スワップなら `src/execution/planner.ts` です。各ロジックの実装場所は次の通りです。

| ロジック | 実装箇所 | 挙動 |
| --- | --- | --- |
| 利用率閾値 | `types.ts:76` | `HIGH_UTILIZATION_THRESHOLD = 90` |
| core 適格 | `allocation.ts:58-67,103-108` | 利用率 90% 以上は不可。利用率不明は「逼迫」としない |
| satellite 上限 | `allocation.ts:128-157` | min(組入 30%, 引出可能額の 1%) |
| 全額投入 | `allocation.ts:108-124` | 最高 APR 市場が流動的なら分散しない |
| 未配分フォールバック | `allocation.ts:161-175` | 安全な市場がなければ超過分は未配分 |
| 緊急引き出し例外 | `rebalance.ts:174-185` | 利用率 90% 以上（ハードコード）で最短保有 48 時間を免除 |
| 移動判断 | `compare.ts:72-157` | 回収日数 vs 保有期間。流動性は考慮しない |
| venue 除外（DEX） | `venueHealth.ts:120-127` → `bestExecution.ts:121-124` | strict=true で「判定不能」も除外 |
| 見積り乖離検知（DEX） | `guards.ts:110-128` | 最良 venue が他 venue と 500bps 超乖離なら壊れたレスポンスと疑う |

## 見つけた不整合と未確認事項

特定した不整合は 2 点です。

- `rebalance.ts:182` が `utilization >= 90` をハードコードしており、`HIGH_UTILIZATION_THRESHOLD`（`types.ts:76`）を使っていない。現行値は一致しますが、閾値を `types.ts` 側で変えると、緊急例外と core 適格判定がズレる。
- `evaluateMove` を単独で呼ぶと、最高 APR が逼迫市場ならそこへ動かす判断になりうる（`compare.ts:76`）。現在の合成では預け入れ先を `planAllocation` が決めるため隠れていますが、単独利用では成立しない。

未確認の点と、検証の限界は次の通りです。

- 「MAMO」はリポジトリ内に一度も出ず、3 件の教訓がどのインシデントに由来するかは未確認。
- HEAD の鮮度はローカルクローンで検証した（reflog の最終操作が `pull --ff-only origin main` で `9a8f4015af6f`、同一 SHA のベースラインスナップショットと 3 対象ファイルの内容を照合）。origin に新しいコミットがあるかは未確認。
- テストを実行していない。挙動を固定するテストが存在することのみ確認。
- テンプレートの「調べる場所: Web」に対し、一次ソースはコードと README のため外部 Web 出典は使わなかった。
- `cli.ts:20` で import されている `evaluateMove` に呼び出し箇所が見つからなかった（import 行のみ）。
- satellite 30%/1% の上限値が妥当かというポリシー判断は検証範囲外。コードが記載ルールと一致するかの検証のみ。

## 次の実装への参考

レポートは次の 3 件を次のアクションとして挙げています。

- `rebalance.ts` の `liquidityEmergency` 判定に `HIGH_UTILIZATION_THRESHOLD` を import して使う。加えて「閾値を下げると緊急例外が発火する」テストを追加し、閾値変更時の同期ずれを防ぐ。
- 「インシデント市場への移動を完全に防ぐ」のが望むルールなら、`planAllocation`・`planRebalance` に `excludedProtocols` 相当の明示パラメータを追加する。「上限で防ぐ」設計を維持するなら、その設計判断を README の allocate 節に 1 行明記する。
- （随伴）`cli.ts:20` の未使用 `evaluateMove` import を削除する。

## まとめ

「実装された？」という検証の問いは、答えが「実装されているが、前提と実装場所がずれている」になることが少なくありません。検証の価値はイエス／ノーの答え自体ではなく、前提を実在の実装場所にあてはめる作業にあります。今回の問いでは、「`allocation.ts` が移動を防止している」という前提が「引出可能額の 1% で上限を置く設計」に、`guards.ts` にインシデント判定があるという前提が「DEX 経路の 500bps 乖離チェック」に置き換わりました。

「実装された？」の Issue を書く側なら、前提の実装場所（ファイルと関数）と期待する挙動を明記しておくと、検証の受け手が前提のズレを指摘しやすくなります。受け手側なら、イエス／ノーに答える前に、そのロジックが実際にどこにあるかを見る順番にするとよいです。今回見つけた 2 つの不整合は上の次のアクションで潰せます。

## 参考

- [リサーチレポート「金利最適化のインシデント対応ルールのコード化と検証」](https://github.com/MizukiSonoko/research/blob/91b74d03a365def7db3d5b29aee7bea7cb610042/reports/2027-01-02-7-%E9%87%91%E5%88%A9%E6%9C%80%E9%81%94%E5%8C%96%E3%81%AE%E3%82%A4%E3%83%B3%E3%82%B7%E3%83%87%E3%83%B3%E3%83%88%E5%AF%BE%E5%BF%9C%E3%83%AB%E3%83%BC%E3%83%AB%E3%81%AE%E3%82%B3%E3%83%BC%E3%83%89%E5%8C%96%E3%81%A8%E6%A3%8C%E8%AF%81.md)（リサーチ #7。この記事の元資料。行番号の参照元）
- [MizukiSonoko/cowbot](https://github.com/MizukiSonoko/cowbot)（検証対象のリポジトリ。Web から 404）
- レポートで検証したファイル: `src/lending/allocation.ts`, `src/lending/types.ts`, `src/lending/rebalance.ts`, `src/lending/compare.ts`, `src/risk/guards.ts`, `src/analysis/venueHealth.ts`, `src/router/bestExecution.ts`, `src/execution/planner.ts`, `src/execution/autoPolicy.ts`, `src/cli.ts`, `README.md`, `tests/lending/allocation.test.ts`, `tests/analysis/venueHealth.test.ts`
