# MCU 开发仓定时同步

工作日同步本机七个开发工作区。发版包 FTP 同步仍是旁边的 `sync-mcu-release`。

## 目录

`E:\AI_Tools\sync-mcu-dev-repos\`

| 文件 | 说明 |
|---|---|
| `sync_mcu_dev_repos.cmd` | 计划任务入口。同步结束后接着跑 `gen-compile-commands\run_gcl.cmd`。晚上传入 `build` |
| `sync_mcu_dev_repos.ps1` | 同步逻辑。`repo sync` 成功后按清单切分支。带 `-Build` 时编译可编的 J6B 仓 |
| `checkout_manifest_branches.py` | 按 `default.xml` 把子仓切到清单分支，规则同各仓的 `syncbr.sh` |
| `parse_repo_status.py` | 区分干净子仓和有已跟踪改动的子仓 |
| `sync.log` | 运行日志 |
| `README.md` | 本说明 |

## 覆盖范围

| 路径 | 方式 |
|---|---|
| `E:\J6B_AD26IDV01_REPO`（魏桥） | `repo sync -c -j1`，再切清单分支 |
| `E:\J6B_AD26IDV01_CARLA_REPO`（CARLA） | `repo sync -c -j1`，再切清单分支 |
| `E:\J6B_RD25IDV03_REPO`（自研 / 五菱J6B） | `repo sync -c -j1`，再切清单分支 |
| `E:\J6B_AD26IDV09_REPO`（AD26IDV09） | `repo sync -c -j1`，再切清单分支 |
| `E:\AD25APA04_REPO` | `repo sync -c -j1`，再切清单分支 |
| `E:\AD26APA01_REPO` | `repo sync -c -j1`，再切清单分支 |
| `E:\AD26APA02_REPO` | `repo sync -c -j1`，再切清单分支 |

有已跟踪改动的子仓跳过，同一工作区里干净的子仓继续。未跟踪文件不挡同步。不用 `-d` / stash / reset。同步成功后按 `default.xml` 切分支，只命名当前 HEAD，不重置到远端。已经在目标分支上的子仓不再重复 `checkout -B`。脏子仓不切分支。不要在定时任务里直接跑 `syncbr.sh`，因为它会再用 `-j4` 同步一次。同步、切分支或晚间编译失败时发飞书通知。

晚上编译看 `mcu_sdk` 及其子仓：同步失败，或这些仓里有 `.vscode` 以外的已跟踪改动时，跳过该仓。`qac_report` 这类仓外改动、以及只改了 `.vscode` 的编辑器配置，不挡编译。各子仓 HEAD 与上次成功编译相同、且已有 `compile_commands.json` 时也跳过。

## 定时任务

| 项 | 早上 | 晚上 |
|---|---|---|
| 任务名 | `SyncMcuSdkGit` | `SyncMcuSdkGitEvening` |
| 计划 | 工作日 08:00 | 工作日 18:30 |
| 执行 | `E:\AI_Tools\sync-mcu-dev-repos\sync_mcu_dev_repos.cmd` | 同上，参数 `build` |
| 做什么 | 同步、切分支、更新 clangd 数据库 | 同步、切分支、编译 J6B，再更新 clangd 数据库 |
| 运行身份 | `jinchao.liu`（需登录，锁屏可） | 同上 |
| 电源 | 电池模式也可启动；错过时刻后会补跑 | 同上 |

```text
schtasks /Query /TN SyncMcuSdkGit /V /FO LIST
schtasks /Query /TN SyncMcuSdkGitEvening /V /FO LIST
schtasks /Run /TN SyncMcuSdkGit
schtasks /Run /TN SyncMcuSdkGitEvening
```
