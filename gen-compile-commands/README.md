# clangd 编译数据库

开发仓同步结束后为七个工程准备 `compile_commands.json`，给编辑器跳转用。本任务自己不编译固件。工作日早上 08:00 在 `SyncMcuSdkGit` 同步后执行；工作日晚上 18:30 在 `SyncMcuSdkGitEvening` 同步和 J6B 编译之后执行。

## 目录

`E:\AI_Tools\gen-compile-commands\`

| 文件 | 说明 |
|---|---|
| `gen_compile_commands.py` | 生成或修正数据库 |
| `run_gcl.cmd` | 计划任务入口 |
| `run_gcl.ps1` | 七个工程依次执行 |
| `gcl.log` | 运行日志 |
| `README.md` | 本说明 |

## 覆盖范围

| 别名 | 工程 | 结果 |
|---|---|---|
| `gclec` | `E:\AD25APA04_REPO\APP` | 生成 `.vscode\compile_commands.json` |
| `gcles` | `E:\AD26APA02_REPO\APP` | 生成 `.vscode\compile_commands.json` |
| `gclfs` | `E:\AD26APA01_REPO\APP` | 生成 `.vscode\compile_commands.json` |
| `gclwq` | `E:\J6B_AD26IDV01_REPO\mcu_sdk` | 修正 `output\objs\compile_commands.json` 的 directory |
| `gclzy` | `E:\J6B_RD25IDV03_REPO\mcu_sdk` | 同上；还没有这份文件就记失败并继续 |
| `gclcl` | `E:\J6B_AD26IDV01_CARLA_REPO\mcu_sdk` | 修正 directory |
| `gcli9` | `E:\J6B_AD26IDV09_REPO\mcu_sdk` | 修正 directory |

J6B 的数据库是编译时 scons 写的。本任务不调用 `bwq` / `bzy` / `bcl` / `bi9`。

## 定时任务

| 项 | 值 |
|---|---|
| 任务名 | `GenCompileCommands` |
| 计划 | 跟在早上 `SyncMcuSdkGit` 和晚上 `SyncMcuSdkGitEvening` 后面，不再单独定在 00:00 |
| 执行 | `E:\AI_Tools\gen-compile-commands\run_gcl.cmd` |
| 运行身份 | `jinchao.liu`（需登录，锁屏可） |

```text
schtasks /Query /TN GenCompileCommands /V /FO LIST
schtasks /Run /TN GenCompileCommands
```
