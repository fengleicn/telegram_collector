# Telegram Collector

简体中文 · [English](https://github.com/fengleicn/telegram_collector/blob/master/README.en.md) · [PyPI](https://pypi.org/project/telegram-collector/) · [版本下载](https://github.com/fengleicn/telegram_collector/releases) · [报告问题](https://github.com/fengleicn/telegram_collector/issues)

一次出游，照片散在两个群，想把照片、视频和原来的说明文字一起收进归档群，又怕发重了。**Telegram Collector** 用你自己的 Telegram 账号做这件事。先看一遍预计会发多少条，再决定要不要同步。

![离线预览扫描 14 条消息，跳过 2 条重复，预计发送 12 条](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/preview.png)

两个来源一共 14 条消息，其中 2 条重复。**`Would send: 12` 表示预计发送 12 条。预览不会发送消息。** 本文截图都用离线示例生成。

| 想做什么 | 命令 | 实际行为 |
| --- | --- | --- |
| 检查配置、查看进度 | `tgc check` · `tgc status` | 只读本机数据 |
| 查聊天 ID | `tgc dialogs` | 连接 Telegram |
| 算一下会发多少条 | `tgc preview` | 联网读历史，使用进度库临时副本 |
| 补历史照片和视频 | `tgc history` | 实际发送匹配的媒体和说明文字 |
| 持续收新消息 | `tgc watch` | 实际发送新内容，按 Ctrl+C 停止 |

> **先确认接收范围。** 每个来源都会发到每个目标。只复制有权分享给所有接收方的内容，保护好配置和登录会话。

## 安装和配置

需要 Python 3.11 或更高版本。在只有自己能访问的目录里运行以下命令。`init` 创建 `tg.ini`，不会覆盖已有文件。

```sh
python -m pip install --upgrade telegram-collector
tgc init
```

1. 在 [my.telegram.org](https://my.telegram.org/) 的 **API development tools** 申请 `api_id` 和 `api_hash`，填进 `tg.ini`。先把两个聊天 ID 字段留空。
2. 运行 `tgc dialogs` 查看聊天 ID。首次登录时输入带国家或地区代码的手机号和验证码。如果开启了两步验证，还需要输入密码。
3. 把来源和目标的 ID 填进 `tg.ini`，保留负号，多个 ID 用英文逗号分隔。

![tgc dialogs 列出 Studio、Field 和 Archive 的聊天 ID](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/chatids.png)

下面示例把 Studio 和 Field 的媒体复制到 Archive。请换成自己的凭据和聊天 ID。

```ini
[default]
api_id = 123456
api_hash = YOUR_32_CHARACTER_API_HASH
session_name = tg_session
src_dialog_ids = -1001234567890, -1001234567891
dest_dialog_ids = -1009876543210
poll_interval = 5
```

同一聊天不能同时作为来源和目标。请确认你在每个目标都有发言权限。

## 预览与同步

```sh
tgc check
tgc preview --media photo --since 2026-07-01 --until 2026-07-31
```

`check` 离线检查配置。`preview` 连接 Telegram，使用进度库的临时副本，不改变已保存的进度。请核对来源、目标和预计发送数。预览无法验证发言权限。

**运行 `history` 会实际发送消息。** 确认后沿用预览时的筛选条件，再用 `status` 离线查看进度。

```sh
tgc history --media photo --since 2026-07-01 --until 2026-07-31
tgc status
```

![按日期筛选后发送 7 张照片，status 显示目标累计发送数和各来源的进度](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/progress.png)

| 需要做什么 | 命令或参数 |
| --- | --- |
| 补全部历史照片和视频 | 先用 `tgc preview` 预览，确认后运行 `tgc history` |
| 只收新视频 | `tgc watch --media video`，按 Ctrl+C 停止 |
| 筛选类型 | `--media photo`、`--media video` 或默认的 `--media all` |
| 限定日期 | 仅 `preview` 和 `history` 支持 `--since`、`--until`，可单独使用，按 UTC 计算，含起止当天 |
| 换配置文件 | 任意命令都可加 `--config PATH`，相对会话路径从配置文件所在目录算起 |
| 使用 SOCKS5 | 在 `tg.ini` 中设置 `use_proxy = true`，填写 `proxy_ip` 和 `proxy_port` |

## 续传和去重

- 每组监听条件首次运行 `watch` 时从当前最新消息之后开始，默认每 5 秒检查一次。重跑原命令会补停机期间的消息。想收更早的内容，用 `history`。
- 不同筛选条件分别保存扫描进度，共用发送记录。同一账号向同一目标发送时，按媒体类型和 Telegram 媒体 ID 去重。重新上传可能产生新 ID。
- 每次发送成功后立即保存记录，整批完成后更新扫描进度。遇到限流会等待。中断后可重跑原命令。若 Telegram 已收到消息而本地尚未记下，重试可能重复发送。

### 换掉筛选条件，会再发一遍吗？

刚才只发了 7 月的 7 张照片。对同一批数据再跑一次不带筛选的 `tgc preview`，会跳过 9 条重复记录，还剩 5 条。用 `tgc history` 发完这 5 条，再预览就是 0 条。

![取消日期和类型筛选，预览显示还有 5 条可发送](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/remaining.png)

[7 月筛选结果](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/july.png) · [发完剩余 5 条再预览](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/done.png) · [命令一览](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/commands.png)

## 隐私和权限

保护好 `tg.ini`（应用凭据）、`tg_session.session`（登录授权）和 `tg_session.tgc.sqlite3`（账号、聊天、媒体标识和进度）。预览也可能更新登录会话。请勿共享这些文件、公开未打码的输出或让多个进程共用会话。删除数据库会丢失去重记录，无法撤回已发送的消息。

工具会拒绝已知禁止转发的来源，跳过受保护消息、限时媒体、自动删除消息、服务消息和网页预览。这些检查无法替你判断版权或当事人是否同意。媒体仍在 Telegram，SQLite 只记录进度与发送标识等信息。

## 致谢与权利说明

感谢 [Telethon](https://docs.telethon.dev/) 维护者把 Telegram 的异步接口整理成易于使用的 Python 库。本项目由我独立维护，与 Telegram 和 Telethon 无官方隶属、联合运营或背书关系。相关名称、商标归各自权利人。仓库目前没有单独授予软件再分发许可。如需转载或分发代码，请先联系我确认授权范围。

请遵守 [Telegram API 条款](https://core.telegram.org/api/terms)与[服务条款](https://telegram.org/tos)。能看到一条消息，并不意味着可以把它转给别人。使用工具不会取得消息或媒体的再传播权。请尊重禁止转发设置、隐私和著作权，并取得必要同意。

如仓库或示例涉及您的权益，请把具体链接和简要说明发到 [673319230@qq.com](mailto:673319230@qq.com)。我会核查，必要时及时移除或更正。请勿发送验证码、会话文件或私人聊天导出包。我无法访问或删除其他用户自行复制的聊天内容。
