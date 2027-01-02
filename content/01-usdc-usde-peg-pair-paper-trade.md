---
title: USDC と USDe、ペグペアの事前登録と 30 日ペーパートレードの手順
date: 2027-01-02
tags: [tech]
draft: false
---

USDC と USDe、どちらも米ドルにペグした安定coinのペアで、実資金を動かさずに 30 日間のペーパートレードを試したい人、ペアの登録の仕方やデータの積み方が分からない人向けの記事です。Base で DEX の実行価格を測る個人リポジトリ（cowbot）を使って、ペアの登録、乖離の確認、record コマンドを 5 分ごとに 30 日間回す手順を書きます。避けられるのは、過去データは取れないことに気づかずに 30 日間の積みから始めることと、実測値が手元にあるのに既定値のまま運用を始めることです。

## 結論

実際にリポジトリで確認した結果です。USDe は Base のトークン一覧に登録済みで、ペアの事前登録に必要な新規追加とコード変更はありません。scan コマンドを USDC を基準に実行すると、USDe が候補に自動で入り、乖離・往復コスト・venue が出力されます。

30 日間のデータは前方サンプリングのみです。アダプタはライブ見積りしか返さず、cron で 5 分ごとに回すと 30 日で 8,640 サンプルになります。サンプルに対して取引ルールを再生して損益を出す関数が無く、現状は統計の出力のみです。パラメータの調整は 3 点で、往復コストを実測値に置換すること、entry/exit の閾値を 30 日データから再導出すること、建玉上限を引き下げることです。USDe のペグ維持構造は USDC より弱いからです。

## なぜ USDC と USDe か

USDe は Ethena の合成ドル資産 [3] で、USDC とともに 1 米ドルにペグした安定coinです。両者の実行価格に乖離が出たら、安い側を持って回復を待ちます。このリポジトリが想定するペグペアの戦略はこれです。

USDe のペグ維持は USDC と違います。USDC はいつでも 1 対 1 で米ドルに償還できますが、USDe の mint/redeem はホワイトリスト化されたユーザーのみが実行でき、オンデマンド償還の余力は backing 資産の約 0.50%（stablecoin 比率 4% から体系的に補充）まで限定されています [4]。下がった価格を買い戻す力が弱いので、稀な大きな損失の発生頻度は高い想定にします。

Curve という主流動性場では、2025-10 の暴落時の USDe の低下は 0.3% に留まりました。Binance 上では一時約 68 セントまで下がって長期回復です [5]。他社報道では一時 $0.65 まで下落し、関連して $19.37B の建玉解消が発生したとあります [6]。DEX 経由の見積りと CEX の引用値は大きくずれ、venue ごとに乖離の分散が違います。この違いが後述のパラメータ調整の根拠になります。

## ペア登録と scan

登録は 2 つのリストです。トークン定義は src/core/types.ts の TokenInfo スキーマで、address、symbol、decimals の 3 フィールドのみ。候補リストは src/config/tokens.ts の PEGGED_USD_SYMBOLS で、scan コマンドがこれを読み、基準通貨に対する各シンボルの乖離を順に測ります。ペアを追加したいなら、売りたい側トークンが候補リストに入っていればよく、コードへの追加はありません。

USDe は Base（chain ID 8453）のトークン一覧に既に入っており、候補リストにも含まれます。アドレスは 0x5d3a1Ff2b6BAb83b63cd9AD0787074081a52ef34、decimals は 18 です。

Pharos Watch が Base の USDe 契約を同じアドレスで掲載しています [2]。Ethena 公式ドキュメントでは Ethereum 版が別のアドレスです [1]。チェーンごとにアドレスが異なるので、リポジトリの「追加時は必ず cast call で確認」という慣習と整合します。今回の調査では、ペアの事前登録は「登録済みであることを確認する」の 1 ステップで終わりました。

`cowbot scan --sell USDC` は同じ候補リストから候補を作るため、USDe の行（乖離・往復コスト・解消時上限・venue）がそのまま出力されます。30 日間の運用を始める前に、このコマンドと `cowbot roundtrip --sell USDC --buy USDe` を先に実行し、現在の乖離と往復コストを記録しておきます。往復コストの実測値は後述のパラメータにそのまま入ります。

## 30 日間のペーパートレードの回し方

record コマンドがデータを積みます。1 サンプルずつ、samplePegRate 関数を経由して KyberSwap、ParaSwap、OpenOcean の 3 アダプタに実行見積りを求め、最良の実行パスを選んだうえで data/peg-samples.jsonl に追記します。3 アダプタとも Base 8453 に対応し、API キーは不要です。ストアは追記専用で、過去のサンプルは書き換えません。

制約は、アダプタがライブ見積りしか返さないことです。履歴 API が無いので、このリポジトリでは「過去 30 日」は取れません。バックフィルするなら外部の歴史上値を使う形になり、ミッド価格を使うとスプレッドが過小評価されます。30 日は前方サンプリングが前提です。

間隔は 5 分です。1 サンプルはアダプタ 3 回の見積り呼び出しなので、5 分間隔だと 30 日で 8,640 サンプル、見積り呼び出しは合計で約 25,900 回。1 分間隔なら 43,200 サンプル、約 129,600 回です。既存の signals.jsonl は 5 分間隔の慣習で、analyze コマンドの判定基準は「平均回帰判断に最低数日〜数週間」なので、30 日で 5 分間隔はそれを満たします。

record コマンドは指定したサンプル数で終了します。30 日間を回すには cron か systemd で 5 分ごとに `record --samples 1 --interval 30` を投げる形です。欠測は許容され、analyze は先頭と末尾のタイムスタンプから観測期間を算出します。

既存の paperTrade は signals.jsonl 上の ETH⇄USDC 切替のシミュレーションのみです。peg ペアに対しては summarizeSamples が統計を出すだけ。足りないのは、decidePegAction という取引ルールをサンプルに再生して損益を出す replacer 関数です。雛形には paperTrade.ts の simulate 関数を使えます。コード変更としては、この新規実装が 1 つだけです。

## パラメータの調整は 3 点

| 項目 | 現状 | USDC-USDe への調整 |
|---|---|---|
| 往復コスト（roundTripCostBps） | CLI 既定 10。コメントに「実測値を入れること。既定値は使わない前提」 | `cowbot roundtrip --sell USDC --buy USDe` の Base 実測値に置換 |
| entry/exit 閾値（entryDeviationBps / exitDeviationBps） | CLI 既定 30 / 5 bps | 30 日蓄積後の analyze の閾値到達率（fractionAboveEntry）と maxBps から再導出 |
| 取引比率（tradeFractionBps） | 既定 10000、つまり全額 | 建玉上限を絞る |

建玉上限を引き下げる理由です。乖離が exit と entry の閾値の間にとどまる間、decidePegAction は安い側を持ち続けます。その安い側が USDe なら、恒久的なペグ乖離が最大の損失源になります。コード自体がペグ戦略は保険の売り手の仕事だと警告していて、そのリスクは USDe の方が大きい [4]。USDe の買い戻し力は USDC より弱いので、恒久的な乖離が起きる確率も高い想定にします。

## 未確認の点

Pharos Watch [2] と 99Bitcoins [6] は検索スニペットレベルの確認のみで、本文は未読です。$0.65 から 0.68 への下落は、本文を読んだ Gate Learn [5] と同旨の CCN 報道スニペットの 2 独立情報源で一致しています。

3 アダプタの無料枠レート制限の公式数値は未確認です。本文の呼び出し数（30 日合計で約 25,900 回から約 129,600 回）は制限以下だと思われますが、保証ではありません。2026 年の USDe 乖離事例は検索しておらず、直近 14 か月のデペッグ頻度は不明です。

Ethena 公式の 2025-10 インシデント post-mortem は未読です。Gate Learn は Gate が個人（hosseeb）の分析を再録したもので、Curve の流動性「数億ドル」のような記述は一次出典（取引所データ）ではありません。リポジトリ内の gas 実測値は約 $0.013 / swap（2026-07 時点）で、数ヶ月古い可能性があります。「過去 30 日分のデータでペーパートレード」を厳密に満たす履歴見積りデータは、このリポジトリのアダプタでは取得できません。前方サンプリング前提を推奨した理由です。

## 次にやること

まず `cowbot scan --sell USDC` と `cowbot roundtrip --sell USDC --buy USDe` を実行し、乖離と往復コストの実測値を記録します。続けて cron で 5 分ごとに `record --samples 1 --interval 30` を回して 30 日分を前方サンプリングします。並行して、decidePegAction を jsonl に再生する replacer を paperTrade.ts の simulate に倣って src/analysis/ に追加し、30 日分の模擬 P&L を出します。

蓄積後に analyze の閾値到達率と maxBps で 3 つのパラメータを確定し、本番デプロイの可否を判断します。

## 参考

1. Ethena Docs, Key Addresses: https://docs.ethena.fi/technical-design/key-addresses
2. Pharos Watch, USDe (Ethena) Stablecoin Risk Profile: https://pharos.watch/stablecoin/usde-ethena/
3. Ethena Docs, How USDe Works: https://docs.ethena.fi/overview/how-usde-works.md
4. Ethena Docs, Peg Arbitrage Mechanism: https://docs.ethena.fi/protocol-overview/peg-arbitrage-mechanism.md
5. Gate Learn（hosseeb 寄稿）, Did Ethena Really Depeg?（2025-10）: https://www.gate.com/learn/articles/did-ethena-really-depeg
6. 99Bitcoins, Crypto Crash Wipes $20B as Ethena USDe Depeg Revives LUNA Flashbacks: https://99bitcoins.com/news/presales/crypto-crash-wipes-20b-as-ethena-usde-depeg-revives-luna-flashbacks/
