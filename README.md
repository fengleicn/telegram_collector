# Telegram Collector

[![PyPI](https://img.shields.io/pypi/v/telegram-collector?color=087e8b)](https://pypi.org/project/telegram-collector/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-356e9e)](https://www.python.org/downloads/)
[![Telethon](https://img.shields.io/badge/Telethon-1.x-22577a)](https://docs.telethon.dev/en/stable/)
[![SQLite](https://img.shields.io/badge/state-SQLite-425466)](https://sqlite.org/)

**简体中文** · [English](https://github.com/fengleicn/telegram_collector/blob/master/README.en.md)　|　[PyPI](https://pypi.org/project/telegram-collector/) · [更新记录](https://github.com/fengleicn/telegram_collector/releases) · [问题反馈](https://github.com/fengleicn/telegram_collector/issues)

**先看会发到哪里、发多少条，再决定是否同步。** `tgc` 是一个全英文命令行工具，用于把你有权分享的 Telegram 照片、视频及说明从多个聊天复制到一个或多个目标。支持历史补齐、持续监听、按目标去重和中断续传。

![离线示例，检查两个来源和一个目标，预览 14 条消息并跳过 2 个重复项](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/preview.png)

图中用离线测试数据运行了真实 CLI。Studio 和 Field 各有 7 条消息，两个来源有 2 项相同媒体，预计向 Archive 发送 12 条。**预览阶段发送 0 条。**

## 第一次使用

先在私有工作目录中安装并生成配置。需要 Python 3.11 或更高版本。`init` 会保留已有的 `tg.ini`。

```sh
python -m pip install --upgrade telegram-collector
tgc --version
tgc init
```

如果找不到 `tgc`，可使用 `python -m telegram_collector --help`，其他命令同理。

1. 在 [Telegram 开发者页面](https://my.telegram.org/) 的 **API development tools** 获取自己的 `api_id` 和 `api_hash`，填入 `tg.ini`。
2. 运行 `tgc dialogs`，按提示输入带国家区号的手机号、验证码，以及已启用的两步验证密码。查 ID 时可以暂时留空来源和目标。
3. 把来源 ID 填入 `src_dialog_ids`，目标 ID 填入 `dest_dialog_ids`。保留负号，用英文逗号分隔。**每个来源都会发往每个目标**，两组 ID 不能重叠。
4. 依次执行 `tgc check` 和 `tgc preview`。核对聊天名称、ID 与预计发送量，再从下表选择同步方式。相同会话的命令请依次执行。

| 想做什么 | 命令 | 执行范围 |
| --- | --- | --- |
| 创建配置 | `tgc init` | 在本地生成模板，不覆盖已有文件 |
| 检查配置 | `tgc check` | 离线校验格式与路由，无法确认凭据或聊天权限 |
| 找到聊天 ID | `tgc dialogs` | 登录并列出当前账号可见的聊天 |
| 预估历史发送量 | `tgc preview` | 连接 Telegram，使用临时进度副本。同一条发往两个目标计两次 |
| 补齐历史 | `tgc history` | 扫描到本轮开始处理各来源时的最新消息，然后退出 |
| 只监听新增 | `tgc watch` | 首次从各来源当前位置开始，重启后接着上次监听进度处理 |

按 **Ctrl+C** 停止，重新执行原命令即可继续。首次从 `history` 切换到 `watch` 之间有时间差，之后可再跑一次 `history` 补齐这段时间的新增消息。

## 配置示例

下方凭据和聊天 ID 均为占位值，请全部替换。每条子命令都接受 `--config`，例如 `tgc preview --config ~/private/tg.ini`。

```ini
[default]
api_id = 123456
api_hash = YOUR_32_CHARACTER_API_HASH
session_name = tg_session

src_dialog_ids = -1001234567890, -1001234567891
dest_dialog_ids = -1009876543210
poll_interval = 5

use_proxy = false
proxy_ip = 127.0.0.1
proxy_port = 7890
```

相对会话路径从配置文件所在目录计算。如需 SOCKS5，启用 `use_proxy` 并设置主机、端口。`poll_interval` 是每轮监听结束后的等待秒数。

## 为什么可以中断后继续

| 机制 | 行为与边界 |
| --- | --- |
| 分批处理 | 每批最多 100 条。历史模式在批内优先处理较大的媒体。监听按消息顺序，每轮每个来源最多一批，默认等 5 秒再开始下一轮。 |
| 按目标去重 | SQLite 按账号、目标、媒体类型和 Telegram 媒体 ID 记录成功发送。跨来源、跨模式共享记录。大小相同不会合并，重新上传产生新 ID 时可能再次发送。 |
| 断点恢复 | 每个目标成功后立即记账，整批完成才推进游标。若 Telegram 已接收消息但本地尚未收到确认或写入记录，重试仍可能重复。 |
| 限速与重试 | 收到频率或慢速模式限制后按 Telegram 要求等待。临时网络或服务端错误依次等待 2、4、8 秒，重试耗尽后停止并保留进度。 |

> **从 0.2.x 迁移**　0.3.0 使用英文子命令，移除了旧参数和 `TelegramCollector` 类。旧版本没有发送记录，无法自动追溯去重。只需新消息就从 `watch` 开始，需要历史时先做 `preview`。

## 数据和使用责任

- **仅处理获准复制与分享的内容。** 工具拒绝已知禁止转发的来源，跳过受保护消息、限时媒体、自动删除消息、服务消息和网页预览。能访问聊天不等于获得转载许可。
- `tg.ini` 含应用凭据，`tg_session.session` 含登录会话。请限制本地文件访问，不要提交、分享或截图。`preview` 会登录并可能更新会话。
- `tg_session.tgc.sqlite3` 记录账号、聊天和媒体标识及进度，删除后会丢失去重记录。工具不在本地归档媒体文件。已经复制到目标的内容不会随本地进度删除。
- 这是独立工具，与 Telegram 无官方隶属或背书关系。请遵守 [Telegram API 条款](https://core.telegram.org/api/terms)、隐私及著作权要求。发送前请确认所有目标都有接收权限。

## 开发与验证

![tgc --help 的实际英文输出](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/commands.png)

测试使用临时数据库和离线模拟接口，无需真实 Telegram 账号。Windows PowerShell 下把激活命令换成 `.\.venv\Scripts\Activate.ps1`。

```sh
git clone https://github.com/fengleicn/telegram_collector.git
cd telegram_collector
python -m venv .venv
source .venv/bin/activate
python -m pip install -e . build twine ruff
python -m unittest discover -s tests -v
ruff check .
ruff format --check .
python -m build
python -m twine check --strict dist/*
```
