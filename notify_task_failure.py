# Send a Feishu DM when a scheduled MCU task fails.
import argparse
import os
import subprocess
import sys
from datetime import datetime

LARK_CLI = r"C:\Users\jinchao.liu\AppData\Roaming\npm\lark-cli.cmd"
USER_ID = "ou_ef2dc55fd09243e6cc8882125e1b14ac"
ERROR_MARKS = (
    "SYNC_ERROR",
    "BRANCH_ERROR",
    "BUILD_ERROR",
    "GCL_ERROR",
    "NOTIFY_ERROR",
)


def tail_errors(path, limit=12):
    if not path or not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as handle:
        lines = [line.rstrip() for line in handle if line.strip()]
    hits = [line for line in lines if any(mark in line for mark in ERROR_MARKS)]
    if hits:
        return hits[-limit:]
    return lines[-limit:]


def append_notify_error(paths, message):
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = "%s NOTIFY_ERROR %s\n" % (stamp, message.replace("\n", " | "))
    for path in paths:
        if not path:
            continue
        try:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", required=True)
    parser.add_argument("--code", required=True)
    parser.add_argument("--log", action="append", default=[])
    args = parser.parse_args()

    parts = [
        "MCU 自动任务失败",
        "任务: %s" % args.task,
        "时间: %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "退出码: %s" % args.code,
    ]
    for log_path in args.log:
        parts.append("日志: %s" % log_path)
        parts.extend(tail_errors(log_path))
    text = "\n".join(parts)
    proc = subprocess.run(
        [
            LARK_CLI, "im", "+messages-send",
            "--as", "bot",
            "--user-id", USER_ID,
            "--text", text,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "notify failed").strip()
        sys.stderr.write(detail + "\n")
        append_notify_error(args.log, detail)
        return proc.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
