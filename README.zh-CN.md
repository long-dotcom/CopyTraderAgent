# CopyTraderAgent

[English](README.md) | [日本語](README.ja.md) | [한국어](README.ko.md)

CopyTraderAgent 是一个面向 MetaTrader 5 的 Windows 桌面跟单管理器。

它支持一个主账户和多个子账户。主端可以直接复制到同一台机器上的本地子端，也可以通过 Redis 发布交易事件，让其他机器上的子端独立执行。

> 本项目用于自动化研究和运维工具建设，不构成投资建议。请自行承担使用风险，并在实盘资金使用前充分使用模拟账户测试。

## 功能

- 仅支持 MT5，不支持 MT4。
- 一个主账户，多个子账户。
- 本地模式：主端和子端 MT5 终端运行在同一台机器。
- Redis 模式：主端发布交易事件，子端执行器消费并执行。
- 启动后只复制新变化，不回补已有历史持仓或挂单。
- 支持市价持仓、部分减仓、全平、SL/TP 更新、挂单、挂单更新和挂单删除。
- 每个子账户可设置独立手数倍数。
- 每个子账户可设置独立品种映射。
- 严格品种映射：未映射品种会被忽略。
- 可选主账户 Magic 过滤。
- 每个子账户可设置 Magic、滑点和 Comment 模板。
- 启用的子账户必须填写 Comment 模板，且必须包含 `{master_ticket}`；推荐使用 `COPY:{master_ticket}`。
- 子端执行失败会重试，不会阻塞其他子账户。
- 提供 GUI 配置、日志和单文件 exe 构建流程。
- GUI 支持中文和英文界面。

## 运行模式

```text
local             主端 MT5 -> 本地子端 MT5
master_publisher  主端 MT5 -> Redis 事件流
child_executor    Redis 事件流 -> 本地子端 MT5
```

Redis 模式下，主端只发布原始交易事件。子端的手数倍数、品种映射、Magic、滑点和 Comment 模板都在子端执行器机器上配置。

默认 Redis Stream：

```text
copytrader:events
copytrader:results
```

## 跟单规则

手数计算：

```text
child_lot = master_lot * child_multiplier
```

结果会按照子端品种的最小手数和交易步进向上取整。

品种映射为严格模式。示例：

```text
XAUUSD=XAUUSD
EURUSD=EURUSDm
```

如果主账户开仓 `GBPUSD`，但子账户没有 `GBPUSD=...` 映射，该交易会被跳过。

Comment 模板是稳定绑定主/子仓位的必填项。推荐示例：

```text
COPY:{master_ticket}
```

设置后，`{master_ticket}` 会替换为主账户持仓或挂单 ticket。

## 开发运行

```powershell
cd D:\codex\CopyTraderAgent
python -m pip install -r requirements.txt
.\scripts\run_manager.ps1
```

## 构建

```powershell
cd D:\codex\CopyTraderAgent
.\scripts\build_exe.ps1 -Clean
```

输出：

```text
dist\CopyTraderAgent.exe
dist\copy_trader_config.json
```

运行：

```text
dist\CopyTraderAgent.exe
```

`CopyTraderAgent.exe` 同时包含 GUI 和后台引擎入口。

## 配置

GUI 会将配置保存到：

```text
copy_trader_config.json
```

开源使用时，建议提交 `copy_trader_config.example.json`，并将真实的本地 `copy_trader_config.json` 排除在 Git 之外。真实文件可能包含本地 MT5 路径、Redis 地址和账户相关设置。

主要设置：

- 运行模式
- 界面语言（`zh` 或 `en`）
- Redis URL
- Redis 事件 Stream
- Redis 结果 Stream
- 子端执行器起始 Stream ID
- 主账户 MT5 终端路径
- 主账户 Magic 过滤
- 子账户 MT5 终端路径
- 子账户手数倍数
- 子账户 Magic
- 子账户滑点
- 子账户 Comment 模板
- 子账户品种映射
- 轮询间隔
- 重试次数
- 重试间隔
- GUI 日志最大保留行数
- Redis Stream 最大保留条数
- 子账户内存错误列表最大保留条数

## 要求

- Windows
- 开发运行需要 Python 3.10+
- 本地安装 MetaTrader 5 终端
- 分布式主/子模式需要 Redis
- 构建独立 exe 需要 PyInstaller

## 许可证

MIT License。详见 [LICENSE](LICENSE)。
