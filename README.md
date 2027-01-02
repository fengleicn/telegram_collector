# Telegram Collector

简体中文 · [English](https://github.com/fengleicn/telegram_collector/blob/master/README.en.md) · [PyPI](https://pypi.org/project/telegram-collector/) · [版本下载](https://github.com/fengleicn/telegram_collector/releases) · [报告问题](https://github.com/fengleicn/telegram_collector/issues)

`tgc` 用你的 Telegram 账号在聊天之间复制照片、视频和说明文字。你可以按日期和类型补历史消息，也可以持续同步新消息。媒体留在 Telegram，本地 SQLite 数据库记录进度和已发送的媒体标识。

![预览两个来源，扫描 14 条消息，跳过 2 条重复，预计发送 12 条](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/preview.png)

截图均为离线模拟。这里两个来源共 14 条消息，去重后预计发送 12 条。`Would send` 是预估数，**预览不会发送消息**。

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

**每个来源都会发到每个目标。** 同一个聊天不能同时作为来源和目标。只复制有权分享给所有目标的内容，并确认你在每个目标都有发言权限。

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

## 隐私和权限

保护好 `tg.ini`（应用凭据）、`tg_session.session`（登录授权）和 `tg_session.tgc.sqlite3`（账号、聊天、媒体标识和进度）。预览也可能更新登录会话。请勿共享这些文件、公开未打码的输出或让多个进程共用会话。删除数据库会丢失去重记录，无法撤回已发送的消息。

工具会拒绝已知禁止转发的来源，跳过受保护消息、限时媒体、自动删除消息、服务消息和网页预览。本项目与 Telegram 无官方关联或背书关系。请遵守 [Telegram API 条款](https://core.telegram.org/api/terms)，尊重隐私和著作权。
