---
title: cowbot の収益戦略：小資本・Base・自律運用で成立するもの
date: 2027-01-02
tags: [tech, ai]
draft: false
---

小資本（数百ドル）で Base ネットワーク上に自律 Bot を開発・運用したい開発者向けの記事です。Base で回せる収益候補 7 件のうち、LTV と範囲の除外後に残るのは 2 件です。この記事は、調査 #5 の結果から、それがなぜそうなるのか、結果を見てから調整した閾値で判断しないための検証の順番を整理します。この順番を踏まないと、名目利回りが高くてもガスと往復手数料でコスト負けに終わります。

## 結論

「AI が勝手に稼いでくれる」という幻想を捨て、コストとリスクを人間が管理できる範囲へ縮小してはじめて自律運用は成立します。調査した収益候補 7 件はガス・手数料のフィルターをすべて通ります。その中から WETH ループは LTV 55% の上限を超過し、USDe 利回りは Ethereum 主体で範囲外のため、2 件は除外されます。上位に残るのは次の 2 件です。

1 つは USDC 複数バネーユ金利最適化の運用化・強化です。比較（ブレークイーブン判定）、配分（core/satellite 上限）、実行のモジュールは src/lending に 9 割実装済みです。もう 1 つは既存のペグ戦略を USDC↔USDe（Ethena PSM 経路）へ拡張するものです。戦略はペア引数化済みで、再利用はペアの差し替えだけです。

この 2 件が上位になるのは、実装が既存コードに近く、必要なデータは無料公開 RPC の view 関数から取れ、Base のスワップガスが約 $0.002（2026-12-31 時点、Chaingate）で小資本では無視でき、リスクは既存の kill switch と建玉上限で収まる、という 4 点です。

残り 5 件は、LST キャリーが現在負の EV で、LST ペグ套利と DEX 原子套利が監視または低優先です。全候補に共通する検証規律は閾値を過去データだけで事前登録し、30 日以上のペーパー・ライブ運用では再調整しないことです。年率は単利で算出し、毎日 00:00 UTC のスナップショットのみ公開し、最大ドローダウンは戦略ごとに事前登録し、ペグ類は発動 10 回未満なら「機会なし」と判定します。

## Bot が収益を必要とする理由

cowbot はローカル LLM で 5 分サイクルを回し、Base 上の DeFi 操作を自律実行する Bot です。戦略のパラメータ（LTV 上限、キャリー建玉、判定期間）は人間が事前に承認して登録し、Bot はその範囲内で実行とログを残します。いま Bot はガスと LLM 計算だけを消費して収益が出ていないので、「$500 程度の小資本で Base に置くなら、どの収益モデルが成立するか」が問いになりました。

小資本はすべての判断を決める前提です。$500 なら 1 回の利益はセント単位から数ドルまでで、検証期間は金利サイクル（4 週）を 1 回以上含まないと判断できません。

コストで切ると候補リストの大半は落ちます。最初のフィルターは利回りではなくコストです。

## 候補はまずコストで切る

コスト側の実測は 2 つあります。1 つは Base のスワップガスで、1 回あたり約 $0.002（0.006 gwei、2026-12-31）。もう 1 つは本项目の往復コストで、片道 5bps + ガス $0.01 です。1 回の利益がこの往復コストを回収できない候補は、名目利回りが高くても小資本では成立しません。

一方で「バネーユを動かす」のは小資本でも安い。$500 を Aave V3 Base の USDC 供給（APR 3.63%）に置けば年 $18 で、年 20 回動いてもコストは $0.40 程度です。金利最適化には余裕があります。套利系は 1 回の利益が bps 単位なので、乖離が往復コストを超えるかが問題になります。

7 件はこのコストフィルターをすべて通ります。

| # | 候補 | 想定年率 | 判定 |
|---|---|---|---|
| 1 | USDC 複数バネーユ金利最適化 | 3.6–4.1% | 上位 1 |
| 2 | USDC↔USDe ペグ套利（PSM 経路） | 不明（イベント型） | 上位 2 |
| 3 | LST キャリー（wstETH 担保 + USDC 借入） | 現在負 | 監視、プラス化で実行 |
| 4 | LST ペグ套利（wstETH/cbETH↔WETH） | 不明（イベント型） | 監視 |
| 5 | WETH ループ（cbETH 担保→WETH 借入→wrap） | 8.45%（約 12x） | LTV 上限超過 |
| 6 | USDe/sUSDe 利回り保有 | sUSDe 平均 6.14% | 範囲外（Ethereum 主体） |
| 7 | DEX 原子套利 / フラッシュローン | 不明 | 低優先 |

上位 2 件は次の 2 つの節で説明します。残り 5 件が上位に入れなかった理由は、そのあとに挙げます。

## USDC 複数バネーユ金利最適化（上位 1）

仕組みは Aave V3、Moonwell、Compound V3、Morpho vault のうち供給利回りが高いバネーユに USDC を置き、金利差が移動コストの回収を正当化するときのみ rebalance することです。APR、利用率、引出可能額は無料公開 RPC の view 関数から読み取れます。

比較（ブレークイーブン判定）、配分（core/satellite 上限）、実行のモジュールは src/lending に実装済みです。

リスクは 2 つあります。1 つは相手先で、2026-08-27 に Moonwell が MAMO の価格操作で $8.7M の流出を出しています（CertiK 報告）。もう 1 つは流動性で、Aave V3 Base USDC の利用率は 86.17% です。

プロジェクト実測では、Moonwell の利用率が 93.5% に達したタイミングで USDC APR が 32.72% へ急騰しています（2026-08-16）。高利のバネーユは出口が細いので、rebalance の判断を 1 回のスナップショットに任せることはできません。

検証は次の通りです。core/satellite 上限（satellite はポートフォリオ 30% 以下かつ市場の引出可能額の 1% 以下）を正規化し、インシデント後の satellite 停止ルールを src/risk/guards.ts に追加し、30 日ペーパーで単利ベースに判定します。

## USDC↔USDe ペグ套利（上位 2）

Base では Ethena PSM が USDe と USDC の 1:1 交換を保証するため、DEX の見積りが乖離しても構造的に戻ります。乖離が往復コスト（5bps + ガス）を超えたら割安側へ入り、収束で手仕舞いします。方向への賭けはありません。既存のペグ戦略が「保険の売り手」の構造を明記しているのは、この非対称性を建玉上限で制御できるためです。

$500 で乖離 20bps は $1 で、1 回の利益は小さいです。この候補が賭けるのは、構造的な乖離の頻度と、PSM が保証する出口です。

既存のペグ戦略（USDC↔USDT/LUSD ペア）は、乖離 117bps が往復コスト 139bps に届かないとして「機会なし」と判定済みです。USDC↔USDe は同じ仕組みを 1 ペア分拡張するもので、pegScan のサンプリングと paperTrade のコストモデルはそのまま再利用できます。PSM の見積りは新規アダプタが必要ですが、view 関数の無料 RPC で取れます。

リスクは USDe 側にあります。Ethena は 2026 年に USDe の裏付けを perp 主体へ再構築し、株式 perp へ拡大しています（最大資金調達率 17.5%）。PSM の在庫は有限で、USDe の Base 規模は極小です（90 日転送額が約 $42K）。

検証は上位 1 と同じです。閾値を事前登録して 30 日以上のペーパーを回します。

## 残り 5 件が上位に入れなかった理由

LST キャリー（wstETH 担保 + USDC 借入）: stETH の正味利回りは 2.38%（2026 年 1–9 月、Bitquery）で、USDC 借入 4.68% に届きません。プロジェクト実測は -0.3% です。監視のみで、借入 APR がステーキング利回り + コストを下回り続けることをトリガーにします。src/leverage/carry.ts には縮小提案（8% × 3 日）のガードが既存です。

LST ペグ套利（wstETH/cbETH↔WETH）: wstETH/cbETH が WETH に対して depeg するイベント型で、src/risk/lstPeg.ts が監視済みです。リスクは depeg の恒久化（償還キュー）です。

WETH ループ（cbETH 担保→WETH 借入→wrap）: Harvest が Base の Aave looping で 8.45%（2026-11、cbETH 担保、約 12x）を報告しています。12x は高 LTV 前提で 55% の上限を超過するため、特別リスク枠を作らない限り上位入りしません。

USDe/sUSDe 利回り保有: sUSDe は 54 プールで平均 6.14%（DefiLlama）ですが、トークンは Ethereum 主体で Base への存在はほぼ 0 です。Base 限定の範囲では USDe の受動的利回りは薄く、範囲外扱いにします。

DEX 原子套利 / フラッシュローン: ガス $0.002 なら $500 規模でもガス上は成立しますが、MEV 探索者との競争に勝てず、5 分サイクルのローカル LLM では遅いです。低優先です。

## 事前登録とペーパー検証

全候補に適用する検証規律です。5 つのルールを挙げます。

1. 学習と検証の分離。閾値は IS（過去データ: 金利履歴 + ローカルの signals.jsonl）だけで決めます。OOS は 30 日以上のペーパー・ライブで閾値を凍結し、検証開始の判断をジャーナルに事前登録します。失敗例は典型的な過学習です。IS のシャープレシオ 1.94 が OOS では 0.34 へ落ち、OOS を見た後に条件を足して 0.90 へ持ち上げた、というものです。検証用の期間は完成した戦略の最終評価だけに使います。
2. 指標の発表時刻。毎日 00:00 UTC のスナップショットのみです。資産、発動回数、支払コスト、最大ドローダウンを記録し、週次でサマリを公開します。日中の値は出しません
3. 年率は単利。日次リターンの合計 × 365 で算出します。失敗例では 1 時間複利・手数料なしのバックテストが +1,497% だった戦略が手数料込みでは +112% まで縮みました（同時期の HODL は +129%）
4. 最大ドローダウン。戦略ごとに事前登録します。ペグ類は建玉の 2% まで、キャリー類はヘルス係数ベースで、超過したら即ペーパーを止めます
5. 合格基準。30 日以上（4 週の金利サイクルを 1 回以上含む。入金タイミングの判定は方針メモで 75 日）に、コスト込み単利年率がベースライン（USDC を Aave に放置した場合の 3.63%）を超え、最大 DD が上限内、閾値違反 0 回、ペグ類は発動 10 回以上。未満なら「機会なし」で、USDC↔USDT も同じ結末でした

合格してはじめて本番へ、という順番を守ります。最小サイズで kill switch（data/STOP）付きから開始です。

## 未確認の点

数字は 2026-12-28 〜 2027-01-02 の読み取り時点のスナップショットです。原資料では次の点を確認できていません。

<details>
<summary>原資料の未確認項目 6 件</summary>

- Aave V3 Base の WETH 借入利率は直接確認できていません。aavescan は USDC ページのみ読み、WETH レザーブは JS 描画で数値が取れませんでした。候補 5 の WETH ループの純利回りは Harvest の報告のみで、独立確認がありません
- USDe の Base 上 TVL は未確認です。90 日転送額が約 $42K なので規模は小さいと推測できますが、PSM の Base 在庫量も未確認です
- sUSDe の「Base (0)」は Etherscan の転送ベースの読みです。極小の保有がある可能性は否定できません
- Moonwell MAMO インシデントの $8.7M が補填されたか（償還の有無）は未確認です
- Curve の Base 展開状況が未確認のため、Curve LP 候補は立てていません
- 出典は英語圏の DeFi メディアと二次アグリゲーターに偏ります。数値は読み取り時点のスナップショットで、金利は日単位で動きます（Moonwell は 1 日で 4.06%→32.72% に動く実例があります）

</details>

## まとめ

どの利回りが高いかを先に聞くと、$500 で検証できない数字を追うことになります。先にコストで切り、残ったものを事前登録したルールで検証する、という順番が先にあります。

同じ形の Bot を作るなら、次の一手はここです。

- 回したい収益候補を列挙し、自分の資本規模でのコスト（ガス、往復手数料）を計算して、成立しないものは切る
- 候補ごとに必要なデータが無料公開 RPC の view 関数から取れるか確かめる
- 閾値は過去データだけで決め、検証を始める前に事前登録する
- 30 日以上のペーパーを回り、毎日 UTC のスナップショットだけ公開する
- 本番は最小サイズ + kill switch で始め、発動回数が少なければ「機会なし」と判定して受け入れる

## 参考

- [リサーチレポート: cowbot の収益戦略の候補立案（commit 7d73620）](https://github.com/MizukiSonoko/research/blob/7d73620e4f5307e12695c6466e02add1121c3113/reports/2027-01-02-5-cowbot-の収益戦略の候補立案-小資本-Base-自律運用で成立するものと検.md)（本記事の元資料。データ表と全 15 件の出典を含む）
- [りょうP「botter道2026 今年の検証を振り返る！」](https://note.com/ryo_bitbank/n/ndf6dba89551f)（2026-12-24。学習と検証の分離、単利、最大ドローダウン、失敗例）
- [Aavescan: USDC on Base V3](https://aavescan.com/base-v3/usdc)（供給 3.63% / 借入 4.68% / 利用率 86.17%、2027-01-02 読み取り）
- [Chaingate: Base Gas Fees Now](https://chaingate.dev/gas-tracker/base)（0.006 gwei、スワップ約 $0.002、2026-12-31）
- [PrimeXBT: DeFi lender Moonwell loses $8.7 million after MAMO price manipulation on Base](https://primexbt.com/news/defi-lender-moonwell-loses-8-7-million-after-mamo-price-manipulation-on-base/)（CertiK 報告、2026-08-27）
- [Bitquery: Ethereum Staking Yield Has Halved Since 2021](https://bitquery.io/investigations/ethereum-staking-yield-halved)（stETH 正味利回り 2.38%、2026 年 1–9 月）
- [Harvest Finance: ETH Yield Report November 2026](https://harvest.finance/research/eth-yield-report-november-2026)（Base の WETH Aave Looping が 8.45%、約 12x）
- [DefiLlama: Ethena Staked USDe](https://defillama.com/token/SUSDE)（54 プール、平均 APY 6.14%）
- [Etherscan: sUSDe トークンページ](https://etherscan.io/address/0x9d39a5de30e57443bff2a8307a4256c8797a3497)（USDe の Base 90 日転送額 約 $42K）
- [Ethena Docs: Key Addresses](https://docs.ethena.fi/technical-design/key-addresses)（PSM は Base に展開し 1:1 スワップ）
- [CryptoSlate: Ethena is targeting the $120 trillion Wall Street stock market](https://cryptoslate.com/ethena-is-targeting-the-120-trillion-wall-street-stocks-market-to-hunt-yields-5x-higher-than-bitcoin/)（株式 perp への拡大、最大資金調達率 17.5%）
- [CoinDesk Research: Beyond the Risk-Free Rate](https://www.coindesk.com/research/beyond-the-risk-free-rate-diversified-real-world-yield-in-productive-stablecoins)（2026 年に perp futures を用いて USDe の裏付けを再構築）
- cowbot README（プロジェクト実測: 往復コスト片道 5bps + ガス $0.01、Moonwell 32.72% イベント、core/satellite 設計、既存のペグ戦略）
- cowbot 戦略方針メモ（2026-11-01 承認: LTV 30%、キャリー -0.3%、75 日判定）
