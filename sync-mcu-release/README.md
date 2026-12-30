# MCU 发版包同步

把飞书《五菱泊车项目_版本发布计划_新模板》里已填写 FTP 地址的 MCU 软件包，下载到本机对应的 Release 目录，并解压 MCU 压缩包。

## 定时怎么跑

用的是 Windows 计划任务，不是 Cursor 对话里的循环。

| 项 | 值 |
|---|---|
| 任务名 | `SyncMcuRelease` |
| 计划 | 每天 19:00，从 2026-12-02 起 |
| 执行 | `E:\AI_Tools\sync-mcu-release\sync_mcu_release.cmd` |
| 运行身份 | `jinchao.liu`，需要处于登录状态，锁屏可以 |
| 错过时刻 | 19:00 时电脑在睡眠，醒来后会补跑 |

查看或马上跑一次：

```text
schtasks /Query /TN SyncMcuRelease /V /FO LIST
schtasks /Run /TN SyncMcuRelease
```

任务管理器里也可以搜 `SyncMcuRelease`。

`sync_mcu_release.cmd` 调用本目录的 `sync_mcu_release.py`，标准输出和错误都追加到 `sync.log`。

## 发版之后立刻跑

三个工程的发版说明 `.cursor/skills/mcu-release/SKILL.md` 在「同步到本地」一节约定：飞书发版行写完、且软件包列是 FTP 地址时，执行上面的 cmd。FTP 上还没有这次的目录就跳过，交给当天 19:00 补。

编译阶段不要把本地 `_bin` 拷进 Release 目录。

## 同步范围

只读这三张子表，按 FTP 路径里的工程名落到本地目录：

| 工程 | 子表 | 本地目录 |
|---|---|---|
| AD26APA01（F611S） | 五菱F611S版本发布计划 | `E:\AD26APA01_Release` |
| AD26APA02（E262S） | 五菱E262S版本发布计划 | `E:\AD26APA02_Release` |
| AD25APA04（E262C） | 5_E262C版本发布计划 | `E:\AD25APA04_Release` |

表格：`https://qtiu5p27dc.feishu.cn/sheets/UaDsshK5JhVBlftACCAcfmUUn0c`

每个 `APP[...]` 目录整份下载。其中的 `MCU[...].zip` 解压到同名文件夹。已经存在且大小一致的文件会跳过。解压目录里已有 `project_Merge.s19` 的包不再解压。

## 日志

`E:\AI_Tools\sync-mcu-release\sync.log`

一次正常结束会有这些行：

- `SYNC_PACKAGES <工程> <包数>`：这张表里读到的 FTP 目录数
- `SYNC_SKIP <目录名>`：FTP 上还没有这个目录
- `SYNC_ERROR ...`：读表、下载或解压失败
- `SYNC_DETAIL {...}`：本次新下载的文件数、新解压的 MCU 目录、跳过项和错误
- `SYNC_IDLE`：没有新文件，也没有错误

下载或解压失败时，会用飞书机器人给刘锦超发一条失败通知。

上次手动运行的结果码是 0，表示成功。
