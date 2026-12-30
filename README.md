# Telegram Collector

`tgc` 是一个用 Python 和 Telethon 编写的命令行工具，能把多个 Telegram 聊天中的照片、视频及其说明复制到指定聊天。可以先预览发送量，再同步历史消息，或持续监听新消息。

> **从 0.2.x 升级**  0.3.0 改用英文子命令，移除了旧参数和 `TelegramCollector` 类。旧版本没有保存发送记录，新版无法识别过去已经发过的媒体。只想接收今后的消息时，直接用 `tgc watch`。需要同步历史时，先执行 `tgc preview` 核对范围。

## 安装

需要 Python 3.11 或更高版本。用 pip 从 [PyPI](https://pypi.org/project/telegram-collector/) 安装或升级到最新版本。

```sh
python -m pip install --upgrade telegram-collector
tgc --version
```

如果终端找不到 `tgc`，可以用 `python -m telegram_collector` 代替，例如 `python -m telegram_collector --version`。

## 第一次使用

1. 进入一个私有工作目录，运行 `tgc init` 生成 `tg.ini`。已存在的文件会保留。
2. 在 [my.telegram.org](https://my.telegram.org) 的 **API development tools** 申请应用，把自己的 `api_id` 和 `api_hash` 填入配置文件。
3. 运行 `tgc dialogs`，按英文提示登录。首次登录需要带国家区号的手机号、验证码，以及已启用的两步验证密码。聊天列表中会显示名称和 ID。
4. 在 `src_dialog_ids` 中填写来源，在 `dest_dialog_ids` 中填写目标。保留 ID 的负号，多个 ID 用英文逗号分隔。每个来源的媒体都会发往每个目标，来源与目标不能重叠。
5. 运行 `tgc check` 检查配置，再用 `tgc preview` 确认来源、目标和发送数量。预览会连接 Telegram 并使用本地登录会话，发送量和去重结果只在临时数据库里计算。

下面用虚构的聊天 ID 展示配置格式。请替换 API 凭据和全部聊天 ID。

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

如需 SOCKS5 代理，将 `use_proxy` 设为 `true` 并调整主机和端口。所有命令都支持指定配置文件，例如 `tgc preview --config ~/private/tg.ini`。相对会话路径以配置文件所在目录为准。

## 选择同步方式

| 命令 | 行为 |
| --- | --- |
| `tgc init` | 生成配置模板 |
| `tgc check` | 离线检查配置，不验证 Telegram 凭据或群组权限 |
| `tgc dialogs` | 登录并显示聊天 ID，允许暂时留空来源和目标 |
| `tgc preview` | 预估下一次历史同步的发送次数，同一消息发到两个目标计两次 |
| `tgc history` | 补齐历史消息，到达各来源本次扫描开始时的最新消息后退出 |
| `tgc watch` | 首次从各来源的当前最新消息之后开始监听，以后从上次监听进度继续 |

按 **Ctrl+C** 停止。重新执行相同命令可以继续。首次从 `history` 切换到 `watch` 时，两次启动之间的新增消息可在之后再次运行 `history` 补齐。使用同一会话的命令请依次执行。

## 同步与恢复

- **批处理**　每批最多 100 条。历史同步在每批内优先发较大的媒体。监听按消息顺序处理，每个来源每轮最多一批，默认每轮结束后等待 5 秒。
- **去重**　同一账号发往同一目标的媒体按类型和 Telegram 媒体 ID 去重。跨来源、跨模式共享发送记录。文件大小相同不会被合并，重新上传后 ID 改变的媒体可能再次发送。
- **恢复**　每个目标发送成功后立即登记。整批处理完才推进进度。若 Telegram 已接收消息，但进程在收到确认或写入记录前中断，重试仍可能重复发送。
- **限速**　收到 Telegram 限速提示后按要求等待。同步中的临时网络或服务器错误会按 2、4、8 秒间隔重试，连续失败后停止并保留进度。

## 数据与隐私

仅同步有权复制和分享的内容。工具会拒绝已知禁止转发的来源，跳过受保护消息、限时媒体、自动删除消息和网页预览。

默认的 `tg_session.session` 保存 Telegram 登录凭据。请妥善保管它和 `tg.ini`，不要上传、分享或截图。进度文件 `tg_session.tgc.sqlite3` 只记录账号、聊天和媒体标识及同步进度，删除后会丢失去重记录。程序不会把媒体文件下载到本地归档。

## 开发与测试

如需修改源码或运行测试，请克隆仓库并创建虚拟环境。

```sh
git clone https://github.com/fengleicn/telegram_collector.git
cd telegram_collector
python -m venv .venv
source .venv/bin/activate
```

Windows PowerShell 用户请将最后一行换成 `.\.venv\Scripts\Activate.ps1`。

激活虚拟环境后，以可编辑模式安装项目并运行检查。测试使用临时数据库和离线 Telegram 接口，无需真实账号。

```sh
python -m pip install -e . build twine ruff
python -m unittest discover -s tests -v
ruff check .
ruff format --check .
python -m build
python -m twine check --strict dist/*
```
