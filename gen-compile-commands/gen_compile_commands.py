# -*- coding: utf-8 -*-
"""给编辑器里的 clangd 准备编译数据库，不负责真正编译固件。

clangd 靠 compile_commands.json 知道每个源文件用什么编译器、头文件路径和宏，
才能跳转、补全、画错误。本脚本按工程类型做两件不同的事。

apa：为 TC397 的 APA 工程生成这份数据库。
  扫描 APP 下 CDD、IDRIVE、Project/ASW、Project/BSW、TEST 里的 C/C++ 源文件。
  公共编译选项读 Tools/MAK/MakGen/compile.opt 和 TEST/project_compile.opt，
  丢掉 clangd 消化不了的 HighTec 选项。
  IDRIVE 以外的头文件按文件名复制到 APP/.vscode/include-index，对应 Makefile
  里摊平的 _gen/filegroup/includes/project；IDRIVE 保持原目录。
  结果写到 APP/.vscode/compile_commands.json。该目录已被 git 忽略。
  真正编译仍走各工程的 build.sh。

j6：不扫描源码，也不重新生成数据库。
  J6B 的 compile_commands.json 是 scons 编译时写到 mcu_sdk/output/objs/ 的。
  文件夹改名后，文件里的 directory 可能还指着已经不存在的旧路径，clangd 就找不到源文件。
  本命令只把这个 directory 改成当前 mcu_sdk 的路径。
  文件还不存在时，先执行对应的编译别名（bwq / bzy / bcl / bi9），再运行本命令。

用法:
  python gen_compile_commands.py apa apa04
  python gen_compile_commands.py apa apa02
  python gen_compile_commands.py apa apa01
  python gen_compile_commands.py apa --root E:\\AD25APA04_REPO\\APP
  python gen_compile_commands.py j6 wq
  python gen_compile_commands.py j6 zy
  python gen_compile_commands.py j6 cl
  python gen_compile_commands.py j6 i9
"""
from __future__ import print_function

import argparse
import json
import os
import shutil
import sys

HIGHTEC_CC = r"C:\HighTec\toolchains\tricore\v4.9.3.0-infineon-1.0\bin\tricore-gcc.exe"
HIGHTEC_INC = r"C:\HighTec\toolchains\tricore\v4.9.3.0-infineon-1.0\tricore\include"

PRUNE_NAMES = frozenset({
    "Doc", ".accessors", "ca_prj_spi", "Ca_Prj_Test", "ca_prj", ".git", "_gen",
    "artifacts", ".cursor", "_out", "Tools", ".settings", ".buildframework",
    ".clangd", "build", "CA-Lib", "_log", "ca_prj_eth", ".ude", ".metadata",
    ".vscode", "Lib", "_bin", "__pycache__",
})
PRUNE_PREFIXES = (
    "Project/RTA_BSW/.accessors",
    "Project/RTA_BSW/.buildframework",
    "Project/RTA_BSW/.settings",
    "Project/ASW/Ca_Prj_Test",
    "Project/ASW/Os/module/rtaos/Samples",
)
EXPLICIT_INCLUDES = (
    "IDRIVE",
    "IDRIVE/iros",
    "IDRIVE/types",
    "IDRIVE/nodes/node_pnc_process/pnc_source/handshake",
    "IDRIVE/nodes/node_pnc_process/pnc_source/hpa_control",
    "IDRIVE/nodes/node_pnc_process/pnc_source/wrapperinout",
    "IDRIVE/nodes/node_pnc_process/pnc_source/lonctrlacctorq",
    "IDRIVE/nodes/node_pnc_process/pnc_source/pnc_shared",
    "IDRIVE/nodes/node_pnc_process/pnc_source/ooc",
    "IDRIVE/nodes/node_odometry/odo_source",
    "CDD/CAN_Process",
    "_gen/filegroup/includes/project",
    "Project/EB_MCAL/output/generated/inc",
    "Project/ASW/Os/includes/rtaos",
    "Project/RTA_RTE/src/rte",
)
SKIP_FLAGS = frozenset({
    "-fstrict-volatile-bitfields", "-mcpu=tc39xx", "-maligned-data-sections",
    "-mversion-info", "-std=gnu99", "-fstack-usage", "-fdwarf-control-flow",
    "-mtc162", "-meabi", "-fno-section-anchors", "-x", "-ferror-numbers",
    "-Wunsuffixed-float-constants", "c", "-x c",
})
C_EXT = ".c"
CXX_EXT = frozenset({".cxx", ".cc", ".cpp"})
SKIP_SRC_SUFFIXES = (".pb.cc", ".pb.cpp")
SRC_ROOTS = ("CDD", "IDRIVE", "Project/ASW", "Project/BSW", "TEST")

APA_ROOTS = {
    "apa04": r"E:\AD25APA04_REPO\APP",
    "apa02": r"E:\AD26APA02_REPO\APP",
    "apa01": r"E:\AD26APA01_REPO\APP",
}
J6_ROOTS = {
    "wq": r"E:\J6B_AD26IDV01_REPO\mcu_sdk",
    "zy": r"E:\J6B_RD25IDV03_REPO\mcu_sdk",
    "cl": r"E:\J6B_AD26IDV01_CARLA_REPO\mcu_sdk",
    "i9": r"E:\J6B_AD26IDV09_REPO\mcu_sdk",
}


def posix(path):
    return path.replace("\\", "/")


def rel(root, path):
    return posix(os.path.relpath(path, root))


def should_prune(rel_dir, name):
    base = os.path.basename(str(name).rstrip("/\\"))
    if base in PRUNE_NAMES:
        return True
    normalized = posix(os.path.normpath(rel_dir))
    return any(normalized == prefix or normalized.startswith(prefix + "/")
               for prefix in PRUNE_PREFIXES)


def in_src_roots(rel_dir):
    posix_dir = posix(rel_dir)
    if posix_dir in (".", ""):
        return False
    return any(posix_dir == root or posix_dir.startswith(root + "/")
               for root in SRC_ROOTS)


def is_idrive(rel_dir):
    posix_dir = posix(rel_dir)
    return posix_dir == "IDRIVE" or posix_dir.startswith("IDRIVE/")


def read_opt_flags(path):
    flags = []
    if not os.path.isfile(path):
        return flags
    with open(path, "r") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line in SKIP_FLAGS:
                continue
            if line.startswith("-D "):
                flags.append("-D" + line[3:])
            else:
                flags.append(line)
    return flags


def collect_paths(root):
    sources = []
    flatten_headers = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = rel(root, dirpath)
        dirnames[:] = [
            name for name in dirnames
            if not should_prune(posix(os.path.join(rel_dir, name)), name)
        ]
        for name in filenames:
            full = os.path.join(dirpath, name)
            lower = name.lower()
            ext = os.path.splitext(lower)[1]
            if ext == C_EXT or ext in CXX_EXT:
                if any(lower.endswith(suffix) for suffix in SKIP_SRC_SUFFIXES):
                    continue
                if in_src_roots(rel_dir):
                    sources.append(full)
            elif ext == ".h" and not is_idrive(rel_dir):
                flatten_headers.append(full)
    return sorted(sources), sorted(flatten_headers)


def sync_include_index(include_index, headers):
    copied = 0
    if not os.path.isdir(include_index):
        os.makedirs(include_index)
    for src in headers:
        dst = os.path.join(include_index, os.path.basename(src))
        if (not os.path.isfile(dst)) or (os.path.getmtime(src) > os.path.getmtime(dst)):
            shutil.copy2(src, dst)
            copied += 1
    return copied


def build_includes(root, include_index):
    includes = []
    seen = set()

    def add(path):
        if os.path.isabs(path):
            abs_path = path
        else:
            abs_path = os.path.join(root, path)
        abs_path = abs_path.replace("/", os.sep)
        if not os.path.isdir(abs_path):
            return
        key = os.path.normcase(os.path.abspath(abs_path))
        if key in seen:
            return
        seen.add(key)
        includes.append(posix(os.path.abspath(abs_path)))

    add(include_index)
    add(HIGHTEC_INC)
    for item in EXPLICIT_INCLUDES:
        add(item)
    return includes


def compiler_for(path):
    if os.path.isfile(HIGHTEC_CC):
        return HIGHTEC_CC
    ext = os.path.splitext(path)[1].lower()
    if ext in CXX_EXT:
        return "clang++"
    return "clang"


def generate_apa(root):
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        print("APP 目录不存在: %s" % root)
        return 1
    out_dir = os.path.join(root, ".vscode")
    out_file = os.path.join(out_dir, "compile_commands.json")
    include_index = os.path.join(out_dir, "include-index")

    sources, flatten_headers = collect_paths(root)
    copied = sync_include_index(include_index, flatten_headers)
    includes = build_includes(root, include_index)
    base_flags = []
    base_flags.extend(read_opt_flags(os.path.join(root, "Tools", "MAK", "MakGen", "compile.opt")))
    base_flags.extend(read_opt_flags(os.path.join(root, "TEST", "project_compile.opt")))
    inc_flags = []
    for item in includes:
        inc_flags.extend(["-I", item])

    entries = []
    root_posix = posix(root)
    for src in sources:
        ext = os.path.splitext(src)[1].lower()
        if ext in CXX_EXT:
            lang = ("-x", "c++", "-std=gnu++98")
        else:
            lang = ("-x", "c", "-std=gnu99")
        args = [posix(compiler_for(src))]
        args.extend(lang)
        args.extend(base_flags)
        args.extend(inc_flags)
        args.append("-c")
        args.append(posix(src))
        entries.append({
            "directory": root_posix,
            "file": posix(src),
            "arguments": args,
        })

    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    with open(out_file, "w") as handle:
        json.dump(entries, handle, indent=2)
        handle.write("\n")
    print("Wrote %s" % out_file)
    print("  sources : %d" % len(sources))
    print("  includes: %d" % len(includes))
    print("  headers : %d copied / %d scanned" % (copied, len(flatten_headers)))
    return 0


def retarget_j6(root):
    """把 scons 写出的 directory 改成当前 mcu_sdk。不重新扫描源码。"""
    root = os.path.abspath(root)
    db_path = os.path.join(root, "output", "objs", "compile_commands.json")
    if not os.path.isfile(db_path):
        print("还没有 %s" % db_path)
        print("J6B 的 compile_commands.json 在编译时由 scons 生成，先编一次再运行本命令。")
        return 1
    with open(db_path, "r", encoding="utf-8") as handle:
        text = handle.read()
    marker = '"directory": "'
    start = text.find(marker)
    if start < 0:
        print("文件里没有 directory 字段: %s" % db_path)
        return 1
    value_start = start + len(marker)
    value_end = text.find('"', value_start)
    old_escaped = text[value_start:value_end]
    new_escaped = root.replace("\\", "\\\\")
    if old_escaped == new_escaped:
        print("directory 已经是 %s" % root)
        return 0
    old_field = marker + old_escaped + '"'
    new_field = marker + new_escaped + '"'
    count = text.count(old_field)
    if count == 0:
        print("没有可替换的 directory: %s" % old_escaped)
        return 1
    text = text.replace(old_field, new_field)
    with open(db_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print("Updated %s" % db_path)
    print("  directory: %s" % old_escaped.replace("\\\\", "\\"))
    print("          -> %s" % root)
    print("  entries  : %d" % count)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="生成本机工程的 clangd 编译数据库")
    sub = parser.add_subparsers(dest="kind")

    apa = sub.add_parser("apa", help="为 TC397 APA 工程生成 .vscode/compile_commands.json")
    apa.add_argument("name", nargs="?", choices=sorted(APA_ROOTS), help="apa04 / apa02 / apa01")
    apa.add_argument("--root", help="APP 根目录，指定后忽略 name")

    j6 = sub.add_parser("j6", help="修正 J6B 已有 compile_commands.json 的 directory")
    j6.add_argument("name", choices=sorted(J6_ROOTS), help="wq / zy / cl / i9")
    return parser


def main(argv):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.kind == "apa":
        if args.root:
            root = args.root
        elif args.name:
            root = APA_ROOTS[args.name]
        else:
            parser.error("apa 需要 name 或 --root")
            return 2
        return generate_apa(root)
    if args.kind == "j6":
        return retarget_j6(J6_ROOTS[args.name])
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
