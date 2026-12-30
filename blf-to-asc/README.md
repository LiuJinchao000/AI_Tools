# BLF 转 ASC 使用说明

将 Vector 的 `.blf` 日志转换成 CANoe / CANalyzer 可用的 `.asc` 格式。脚本只用 Python 标准库，不需要安装 `python-can`。

脚本位置：`E:\AI_Tools\blf-to-asc\blf2asc.py`

## 环境

需要已安装 **Python 3.10** 或更高版本。在命令行执行 `python --version` 可以查看当前版本。

## 用法

```bat
python E:\AI_Tools\blf-to-asc\blf2asc.py 输入.blf
python E:\AI_Tools\blf-to-asc\blf2asc.py 输入.blf 输出.asc
python E:\AI_Tools\blf-to-asc\blf2asc.py 输入.blf 输出目录
python E:\AI_Tools\blf-to-asc\blf2asc.py 含blf的目录
python E:\AI_Tools\blf-to-asc\blf2asc.py 含blf的目录 输出目录
```

也可以用 `-o` 指定输出：

```bat
python E:\AI_Tools\blf-to-asc\blf2asc.py 输入.blf -o 输出.asc
```

## 说明

- 不写输出路径时，会在输入文件的同一目录生成同名 `.asc`。例如 `test.blf` 会生成 `test.asc`。
- 输入是目录时，会转换该目录下（不含子目录）所有 `.blf`，默认仍输出到同一目录。这时输出也必须是目录，不能指定单个 `.asc` 文件。
- 目标位置如果已有同名 `.asc`，会被直接覆盖。
- 支持经典 CAN、CAN FD、扩展帧和错误帧。ASC 使用十六进制、绝对时间戳（`base hex  timestamps absolute`）。
- 成功时打印：`完成  输入.blf  ->  输出.asc  (N 帧)`。某个文件失败会打印原因，并继续转换其余文件。

## 示例

把单个文件转到同目录：

```bat
python E:\AI_Tools\blf-to-asc\blf2asc.py D:\logs\test.blf
```

生成 `D:\logs\test.asc`。

指定输出文件名：

```bat
python E:\AI_Tools\blf-to-asc\blf2asc.py D:\logs\test.blf D:\out\test.asc
```

批量转换一个目录里的全部 blf，并输出到另一目录：

```bat
python E:\AI_Tools\blf-to-asc\blf2asc.py D:\logs\blf_dir D:\out\asc_dir
```
