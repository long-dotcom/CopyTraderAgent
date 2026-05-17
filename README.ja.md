# CopyTraderAgent

[English](README.md) | [中文](README.zh-CN.md) | [한국어](README.ko.md)

CopyTraderAgent は MetaTrader 5 向けの Windows デスクトップ型コピー取引マネージャーです。

1 つのマスター口座と複数の子口座をサポートします。マスター側は同一マシン上の子ターミナルへ直接コピーすることも、Redis 経由で取引イベントを配信し、別マシン上の子ターミナルで独立して実行することもできます。

> このプロジェクトは自動化研究および運用ツール用途のものです。投資助言ではありません。利用は自己責任で行い、実資金で使う前にデモ口座で十分に検証してください。

## 主な機能

- MT5 のみ対応。MT4 は非対応。
- 1 つのマスター口座と複数の子口座。
- ローカルモード：マスターと子ターミナルを同一マシンで実行。
- Redis モード：マスターが取引イベントを発行し、子実行器が購読して実行。
- 起動後の新しい変更のみコピー。既存の履歴ポジションや注文はバックフィルしません。
- 成行ポジション、部分決済、全決済、SL/TP 更新、指値/逆指値注文、注文更新、注文削除に対応。
- 子口座ごとのロット倍率。
- 子口座ごとのシンボルマッピング。
- 厳格なシンボルマッピング：未マッピングのシンボルは無視。
- 任意のマスター Magic フィルター。
- 子口座ごとの Magic、スリッページ、コメントテンプレート。
- 有効な子口座ではコメントテンプレートが必須で、`{master_ticket}` を含める必要があります。`COPY:{master_ticket}` を推奨します。
- 子口座での実行失敗はリトライされ、他の子口座をブロックしません。
- GUI 設定、ログ、単一 exe ビルドフローを提供。
- GUI は中国語と英語の表示に対応。

## 実行モード

```text
local             マスターターミナル -> ローカル子ターミナル
master_publisher  マスターターミナル -> Redis イベントストリーム
child_executor    Redis イベントストリーム -> ローカル子ターミナル
```

Redis モードでは、マスター側は生の取引イベントのみを発行します。ロット倍率、シンボルマッピング、Magic、スリッページ、コメントテンプレートなどの子側設定は、子実行器のマシンで設定します。

既定の Redis Stream：

```text
copytrader:events
copytrader:results
```

## コピー規則

ロット計算：

```text
child_lot = master_lot * child_multiplier
```

結果は子側シンボルの最小ロットとボリュームステップに従って切り上げられます。

シンボルマッピングは厳格です。例：

```text
XAUUSD=XAUUSD
EURUSD=EURUSDm
```

マスターが `GBPUSD` を建て、子側に `GBPUSD=...` のマッピングがない場合、その取引はスキップされます。

コメントテンプレートはマスター/子ポジションを安定して紐づけるために必須です。推奨例：

```text
COPY:{master_ticket}
```

設定すると、`{master_ticket}` はマスター側のポジションまたは注文 ticket に置き換えられます。

## 開発実行

```powershell
cd D:\codex\CopyTraderAgent
python -m pip install -r requirements.txt
.\scripts\run_manager.ps1
```

## ビルド

```powershell
cd D:\codex\CopyTraderAgent
.\scripts\build_exe.ps1 -Clean
```

出力：

```text
dist\CopyTraderAgent.exe
dist\copy_trader_config.json
```

実行：

```text
dist\CopyTraderAgent.exe
```

`CopyTraderAgent.exe` には GUI とバックグラウンドエンジンのエントリーポイントが含まれます。

## 設定

GUI は設定を次のファイルへ保存します。

```text
copy_trader_config.json
```

オープンソース利用では、`copy_trader_config.example.json` をコミットし、実際のローカル `copy_trader_config.json` は Git から除外してください。実ファイルにはローカル MT5 パス、Redis エンドポイント、口座固有の設定が含まれる可能性があります。

主な設定：

- 実行モード
- UI 言語（`zh` または `en`）
- Redis URL
- Redis イベント Stream
- Redis 結果 Stream
- 子実行器の開始 Stream ID
- マスター MT5 ターミナルパス
- マスター Magic フィルター
- 子 MT5 ターミナルパス
- 子ロット倍率
- 子 Magic
- 子スリッページ
- 子コメントテンプレート
- 子シンボルマッピング
- ポーリング間隔
- リトライ回数
- リトライ間隔
- GUI ログ最大保持行数
- Redis Stream 最大保持件数
- 子口座のメモリ内エラーリスト最大保持件数

## 要件

- Windows
- 開発実行には Python 3.10+
- ローカルに MetaTrader 5 ターミナルをインストール済み
- 分散マスター/子モードには Redis
- スタンドアロン exe のビルドには PyInstaller

## ライセンス

MIT License。詳細は [LICENSE](LICENSE) を参照してください。
