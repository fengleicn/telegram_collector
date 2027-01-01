# Telegram Collector

简体中文 · [English](https://github.com/fengleicn/telegram_collector/blob/master/README.en.md)　｜　[PyPI](https://pypi.org/project/telegram-collector/) · [版本记录](https://github.com/fengleicn/telegram_collector/releases) · [报错](https://github.com/fengleicn/telegram_collector/issues)

同一张照片，棚拍群里发了一次，外拍群里又转了一次。把两个群的照片整理到一个归档群里，我只想留一份。

`tgc` 就是干这个的。它用你的 Telegram 账号，在你有权分享的聊天之间复制照片、视频和随附的说明。可以补以前的，也可以只收以后发的。文件留在 Telegram，电脑上只记同步进度和发送记录。

![两个来源各 7 条，重复 2 条，归档群会收到 12 条。预览没有发送消息](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/preview.png)

上面是我用两组测试消息跑出来的结果。Studio 和 Field 各 7 条，其中两项媒体的 Telegram ID 一样，所以 Archive 会收到 **12 条**。留意 `Would send`，跑到这里一条都没发。下面的截图接着用这批数据，所有聊天、账号和收发操作都在本地模拟。

## 先把群选对

需要 Python 3.11 或更高版本。在自己能访问的私有目录里执行一遍，`init` 会新建 `tg.ini`，已有文件会保留。

```sh
python -m pip install --upgrade telegram-collector
tgc --version
tgc init
```

> 本文的筛选参数和 `status` 从 **0.4.0** 开始支持。如果 `tgc --version` 显示 0.3.0，想先试新功能可以运行 `python -m pip install --upgrade git+https://github.com/fengleicn/telegram_collector.git@master`。

在 [my.telegram.org](https://my.telegram.org/) 的 **API development tools** 申请自己的 `api_id` 和 `api_hash`，填进 `tg.ini`。先把群号留空，运行 `tgc dialogs`。首次登录要填带区号的手机号、验证码，如果开了两步验证，还需要输入密码。

![tgc dialogs 列出 Studio、Field 和 Archive 三个群及各自的 ID](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/chatids.png)

把前两个群的 ID 填到 `src_dialog_ids`，最后一个填到 `dest_dialog_ids`。负号也要复制。下面用的是示例值，请换成你自己的凭据和 ID。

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

**每个来源都会发到每个目标。** 如果再加一个归档群，上图的 12 条就会各发一份，共 24 次发送。同一个群不能同时当来源和目标。

`tgc check` 可以离线查配置格式。接着跑一次 `tgc preview`，看清屏幕上的群名、ID 和预计条数。预览会连接 Telegram，使用进度库的临时副本，不会改正式进度。它也无法替你确认有没有发言权限。

## 只要七月的照片

```sh
tgc preview --media photo --since 2026-07-01 --until 2026-07-31
```

![七月范围内扫描到 10 条，过滤两条视频和一张重复照片，预计发送七张](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/july.png)

这次只扫到 10 条。两条是视频，另有一张照片重复了，最后剩 **7 张**。起止两天都算，按 **UTC** 划日。只填 `--since` 或 `--until` 也行。`--media` 可以填 `photo`、`video` 或 `all`，省略时两种都收。

确认没选错群，再把 `preview` 换成 `history`。**从这一步开始会实际发送。**

```sh
tgc history --media photo --since 2026-07-01 --until 2026-07-31
tgc status
```

![发送 7 张后，status 显示每个来源上次扫到的消息 ID 和目标累计成功条数](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/progress.png)

`status` 只读本地 SQLite，另开一个终端也能查。`Saved deliveries` 是这个账号向该目标累计成功的条数。`Last scanned ID` 是各来源上次整批处理完的位置，图里的 106 是消息编号，和发送条数无关。

## 后来又想把其他的也留下

直接再跑 `tgc preview`，这次去掉筛选条件。七月那 7 张还在发送记录里。最初的 12 条只剩 **5 条** 要补。

![取消筛选再次预览，14 条中跳过 9 次重复，只需补 5 条](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/remaining.png)

```sh
tgc history
tgc preview
```

![补完最后 5 条后，同样的预览显示待发送 0 条](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/done.png)

每种筛选条件单独记「读到了哪条」，所有条件共用「哪些已经发过」。所以先收照片再补视频，不用删数据库，也不用重新登录。

## 以后只收新视频

```sh
tgc watch --media video
```

第一次启动这组监听时，从各来源当时的最新消息往后收。按 **Ctrl+C** 停止，下次用原命令启动就能补停机期间的消息。要收照片和视频，用 `tgc watch`。切换到一组全新的监听条件时，之前的空档可以用 `history` 补。日期参数只用于 `preview` 和 `history`。

### 几个容易踩的坑

- **同一张图怎么又来了？** 去重看媒体类型和 Telegram 媒体 ID。重新上传可能拿到新 ID。两个文件一样大也不会被当成同一份。
- **第二个目标发失败了怎么办？** 修好权限后重跑原命令。每发成功一个目标就记一笔，整批完成才更新进度。Telegram 已收到、本地还没来得及记下就断线时，重试仍可能重复。
- **看起来停住了？** 历史每批最多 100 条，批内先发较大的文件。监听时按消息顺序轮流读各个来源，每个来源每轮最多一批，默认每轮后等 5 秒。遇到限流按 Telegram 的要求等待，临时网络或服务错误会间隔 2、4、8 秒重试。
- **几份配置怎么切换？** 每条命令都能加 `--config`，例如 `tgc preview --config ~/private/tg.ini`。相对会话路径从配置目录算起。要用 SOCKS5 就打开 `use_proxy`，填写主机和端口。请勿让多个同步进程共用一个会话。
- **找不到命令？** 试试 `python -m telegram_collector --help`。从 0.2.x 升级时，旧参数和 `TelegramCollector` 类已移除，旧版没有发送记录可导入。只想收新消息就先用 `watch`。

![tgc --help 完整英文命令列表](https://raw.githubusercontent.com/fengleicn/telegram_collector/master/docs/commands.png)

## 哪些文件别发给别人

`tg.ini` 里有应用凭据，`tg_session.session` 里有登录授权，即使只预览也可能更新会话。`tg_session.tgc.sqlite3` 记录账号、聊天、媒体标识和进度，删掉会丢失去重记录。旁边的 `.lock` 用来防止两个同步进程同时发送。不要把这些文件或未打码的输出提交到仓库。删除本地文件也不会撤回已经发到目标的消息。

只复制有权分享给所有目标的内容。工具会拒绝已知禁止转发的来源，跳过受保护消息、限时媒体、自动删除消息、服务消息和网页预览。能看到内容不代表获得了转载许可。本项目由个人独立维护，与 Telegram 无官方关联或背书关系。请遵守 [Telegram API 条款](https://core.telegram.org/api/terms)、隐私和著作权要求。

## 在本地跑测试

使用临时数据库和模拟的 Telegram 客户端，全程无需登录。Windows PowerShell 下将激活命令换成 `.\.venv\Scripts\Activate.ps1`。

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
