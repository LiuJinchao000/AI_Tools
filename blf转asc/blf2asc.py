#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将 Vector BLF 日志转换为 CANoe/CANalyzer ASC 格式。无需 python-can。"""

from __future__ import annotations

import argparse
import struct
import sys
import zlib
from datetime import datetime
from pathlib import Path

CAN_MESSAGE = 1
LOG_CONTAINER = 10
CAN_ERROR_EXT = 73
CAN_MESSAGE2 = 86
CAN_FD_MESSAGE = 100
CAN_FD_MESSAGE_64 = 101

NO_COMPRESSION = 0
ZLIB_DEFLATE = 2
REMOTE_FLAG = 0x80
DIR = 0x1
CAN_MSG_EXT = 0x80000000

FILE_HEADER_STRUCT = struct.Struct("<4sLBBBBBBBBQQLL8H8H")
OBJ_HEADER_BASE_STRUCT = struct.Struct("<4sHHLL")
OBJ_HEADER_V1_STRUCT = struct.Struct("<LHHQ")
OBJ_HEADER_V2_STRUCT = struct.Struct("<LBxHQ8x")
LOG_CONTAINER_STRUCT = struct.Struct("<H6xL4x")
CAN_MSG_STRUCT = struct.Struct("<HBBL8s")
CAN_FD_MSG_STRUCT = struct.Struct("<HBBLLBBB5x64s")
CAN_FD_MSG_64_STRUCT = struct.Struct("<BBBBLLLLLLLHBBL")
CAN_ERROR_EXT_STRUCT = struct.Struct("<HHLBBBxLLH2x8s")

DLC_LEN = [0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 16, 20, 24, 32, 48, 64]


def dlc2len(dlc: int) -> int:
    if 0 <= dlc < len(DLC_LEN):
        return DLC_LEN[dlc]
    return dlc


def systemtime_to_timestamp(st) -> float:
    year, month, _dow, day, hour, minute, second, ms = st
    if year == 0 or month == 0 or day == 0:
        return 0.0
    try:
        return datetime(year, month, day, hour, minute, second, ms * 1000).timestamp()
    except ValueError:
        return 0.0


def format_asc_date(dt: datetime) -> str:
    msec = dt.microsecond // 1000 % 1000
    return dt.strftime("%a %b %d %H:%M:%S.{:03d} %Y".format(msec))


class Frame:
    __slots__ = (
        "timestamp",
        "arbitration_id",
        "is_extended_id",
        "is_remote_frame",
        "is_error_frame",
        "is_fd",
        "is_rx",
        "bitrate_switch",
        "error_state_indicator",
        "dlc",
        "data",
        "channel",
    )

    def __init__(self, **kw):
        self.timestamp = kw.get("timestamp", 0.0)
        self.arbitration_id = kw.get("arbitration_id", 0)
        self.is_extended_id = kw.get("is_extended_id", False)
        self.is_remote_frame = kw.get("is_remote_frame", False)
        self.is_error_frame = kw.get("is_error_frame", False)
        self.is_fd = kw.get("is_fd", False)
        self.is_rx = kw.get("is_rx", True)
        self.bitrate_switch = kw.get("bitrate_switch", False)
        self.error_state_indicator = kw.get("error_state_indicator", False)
        self.dlc = kw.get("dlc", 0)
        self.data = kw.get("data", b"")
        self.channel = kw.get("channel", 0)


def parse_blf(path: Path) -> tuple[list[Frame], float]:
    data = Path(path).read_bytes()
    if data[:4] != b"LOGG":
        raise ValueError(f"不是 BLF 文件: {path}")

    header = FILE_HEADER_STRUCT.unpack_from(data)
    header_size = header[1]
    start_timestamp = systemtime_to_timestamp(header[14:22])

    frames: list[Frame] = []
    tail = b""

    def parse_data(buf: bytes) -> bytes:
        pos = 0
        max_pos = len(buf)
        while True:
            try:
                pos = buf.index(b"LOBJ", pos, pos + 8)
            except ValueError:
                return buf[pos:]

            if pos + OBJ_HEADER_BASE_STRUCT.size > max_pos:
                return buf[pos:]

            signature, header_size_obj, header_version, obj_size, obj_type = (
                OBJ_HEADER_BASE_STRUCT.unpack_from(buf, pos)
            )
            if signature != b"LOBJ":
                return buf[pos:]
            next_pos = pos + obj_size
            if next_pos > max_pos:
                return buf[pos:]

            body_pos = pos + OBJ_HEADER_BASE_STRUCT.size
            if header_version == 1:
                flags, _, _, timestamp = OBJ_HEADER_V1_STRUCT.unpack_from(buf, body_pos)
                body_pos += OBJ_HEADER_V1_STRUCT.size
            elif header_version == 2:
                flags, _, _, timestamp = OBJ_HEADER_V2_STRUCT.unpack_from(buf, body_pos)
                body_pos += OBJ_HEADER_V2_STRUCT.size
            else:
                pos = next_pos
                continue

            factor = 1e-5 if flags == 1 else 1e-9
            ts = timestamp * factor + start_timestamp

            try:
                if obj_type in (CAN_MESSAGE, CAN_MESSAGE2):
                    channel, mflags, dlc, can_id, can_data = CAN_MSG_STRUCT.unpack_from(
                        buf, body_pos
                    )
                    frames.append(
                        Frame(
                            timestamp=ts,
                            arbitration_id=can_id & 0x1FFFFFFF,
                            is_extended_id=bool(can_id & CAN_MSG_EXT),
                            is_remote_frame=bool(mflags & REMOTE_FLAG),
                            is_rx=not bool(mflags & DIR),
                            dlc=dlc,
                            data=can_data[:dlc],
                            channel=channel - 1,
                        )
                    )
                elif obj_type == CAN_ERROR_EXT:
                    members = CAN_ERROR_EXT_STRUCT.unpack_from(buf, body_pos)
                    channel, dlc, can_id, can_data = (
                        members[0],
                        members[5],
                        members[7],
                        members[9],
                    )
                    frames.append(
                        Frame(
                            timestamp=ts,
                            is_error_frame=True,
                            is_extended_id=bool(can_id & CAN_MSG_EXT),
                            arbitration_id=can_id & 0x1FFFFFFF,
                            dlc=dlc,
                            data=can_data[:dlc],
                            channel=channel - 1,
                        )
                    )
                elif obj_type == CAN_FD_MESSAGE:
                    (
                        channel,
                        mflags,
                        dlc,
                        can_id,
                        _,
                        _,
                        fd_flags,
                        valid_bytes,
                        can_data,
                    ) = CAN_FD_MSG_STRUCT.unpack_from(buf, body_pos)
                    frames.append(
                        Frame(
                            timestamp=ts,
                            arbitration_id=can_id & 0x1FFFFFFF,
                            is_extended_id=bool(can_id & CAN_MSG_EXT),
                            is_remote_frame=bool(mflags & REMOTE_FLAG),
                            is_fd=bool(fd_flags & 0x1),
                            is_rx=not bool(mflags & DIR),
                            bitrate_switch=bool(fd_flags & 0x2),
                            error_state_indicator=bool(fd_flags & 0x4),
                            dlc=dlc2len(dlc),
                            data=can_data[:valid_bytes],
                            channel=channel - 1,
                        )
                    )
                elif obj_type == CAN_FD_MESSAGE_64:
                    (
                        channel,
                        dlc,
                        valid_bytes,
                        _,
                        can_id,
                        _,
                        fd_flags,
                        _,
                        _,
                        _,
                        _,
                        _,
                        direction,
                        ext_data_offset,
                        _,
                    ) = CAN_FD_MSG_64_STRUCT.unpack_from(buf, body_pos)
                    data_field_length = min(
                        valid_bytes,
                        (ext_data_offset or obj_size)
                        - header_size_obj
                        - CAN_FD_MSG_64_STRUCT.size,
                    )
                    if data_field_length < 0:
                        data_field_length = 0
                    msg_data_offset = body_pos + CAN_FD_MSG_64_STRUCT.size
                    msg_data = buf[msg_data_offset : msg_data_offset + data_field_length]
                    msg_data = msg_data.ljust(valid_bytes, b"\x00")
                    frames.append(
                        Frame(
                            timestamp=ts,
                            arbitration_id=can_id & 0x1FFFFFFF,
                            is_extended_id=bool(can_id & CAN_MSG_EXT),
                            is_remote_frame=bool(fd_flags & 0x0010),
                            is_fd=bool(fd_flags & 0x1000),
                            is_rx=not direction,
                            bitrate_switch=bool(fd_flags & 0x2000),
                            error_state_indicator=bool(fd_flags & 0x4000),
                            dlc=dlc2len(dlc),
                            data=msg_data,
                            channel=channel - 1,
                        )
                    )
            except struct.error:
                return buf[pos:]

            pos = next_pos

    def handle_container(buf: bytes):
        nonlocal tail
        i = 0
        L = len(buf)
        while i + 16 <= L:
            if buf[i : i + 4] != b"LOBJ":
                nxt = buf.find(b"LOBJ", i + 1)
                if nxt < 0:
                    break
                i = nxt
                continue
            _sig, hdr_size, _hver, obj_size, obj_type = OBJ_HEADER_BASE_STRUCT.unpack_from(
                buf, i
            )
            if obj_size < 16 or i + obj_size > L:
                break
            if obj_type == LOG_CONTAINER:
                method, _ = LOG_CONTAINER_STRUCT.unpack_from(buf, i + hdr_size)
                cdata = buf[i + hdr_size + LOG_CONTAINER_STRUCT.size : i + obj_size]
                if method == ZLIB_DEFLATE:
                    try:
                        raw = zlib.decompress(cdata)
                    except zlib.error as exc:
                        print(f"警告: zlib 解压失败 ({exc})", file=sys.stderr)
                        raw = b""
                elif method == NO_COMPRESSION:
                    raw = cdata
                else:
                    raw = b""
                if raw:
                    if tail:
                        raw = tail + raw
                    tail = parse_data(raw)
            i += (obj_size + 3) & ~3

    handle_container(data[header_size:])
    frames.sort(key=lambda f: f.timestamp)
    return frames, start_timestamp


def write_asc(path: Path, frames: list[Frame], start_timestamp: float) -> None:
    if frames:
        started = frames[0].timestamp
        try:
            header_dt = datetime.fromtimestamp(started)
        except (OSError, OverflowError, ValueError):
            header_dt = datetime.now()
    else:
        started = start_timestamp or 0.0
        header_dt = datetime.fromtimestamp(started) if started else datetime.now()

    with path.open("w", encoding="ascii", newline="\n", errors="replace") as f:
        f.write(f"date {format_asc_date(header_dt)}\n")
        f.write("base hex  timestamps absolute\n")
        f.write("internal events logged\n")
        f.write(f"Begin Triggerblock {format_asc_date(header_dt)}\n")
        f.write(f"{0.0: 9.6f} Start of measurement\n")

        last_ts = started
        for msg in frames:
            ts = msg.timestamp if msg.timestamp is not None else last_ts
            if ts < last_ts:
                ts = last_ts
            last_ts = ts
            rel = ts - started if ts >= started else 0.0
            channel = msg.channel + 1 if msg.channel is not None else 1
            if channel < 1:
                channel = 1

            if msg.is_error_frame:
                f.write(f"{rel: 9.6f} {channel}  ErrorFrame\n")
                continue

            arb_id = f"{msg.arbitration_id:X}"
            if msg.is_extended_id:
                arb_id += "x"
            direction = "Rx" if msg.is_rx else "Tx"
            data_hex = msg.data.hex(" ").upper()

            if msg.is_fd:
                flags = 1 << 12
                if msg.bitrate_switch:
                    flags |= 1 << 13
                if msg.error_state_indicator:
                    flags |= 1 << 14
                dlc_code = next((i for i, n in enumerate(DLC_LEN) if n == msg.dlc), msg.dlc)
                line = (
                    f"{rel: 9.6f} CANFD {channel:>3} {direction:<4} {arb_id:>8}  "
                    f"{'':>32} {1 if msg.bitrate_switch else 0} "
                    f"{1 if msg.error_state_indicator else 0} {dlc_code:x} "
                    f"{len(msg.data):>2} {data_hex} {0:>8} {0:>4} {flags:>8X} "
                    f"{0:>8} {0:>8} {0:>8} {0:>8} {0:>8}\n"
                )
                f.write(line)
            elif msg.is_remote_frame:
                f.write(
                    f"{rel: 9.6f} {channel}  {arb_id:<15} {direction:<4} r {msg.dlc:x}\n"
                )
            else:
                f.write(
                    f"{rel: 9.6f} {channel}  {arb_id:<15} {direction:<4} d {msg.dlc:x} {data_hex}\n"
                )

        f.write("End TriggerBlock\n")


def collect_jobs(input_path: Path, output_path: Path | None) -> list[tuple[Path, Path]]:
    if input_path.is_dir():
        files = sorted(p for p in input_path.glob("*") if p.suffix.lower() == ".blf")
        if not files:
            raise FileNotFoundError(f"目录中没有 .blf 文件: {input_path}")
        if output_path is not None and output_path.suffix.lower() == ".asc":
            raise ValueError("输入是目录时，输出也应是目录")
        out_dir = output_path if output_path is not None else input_path
        return [(f, out_dir / (f.stem + ".asc")) for f in files]

    if not input_path.is_file():
        raise FileNotFoundError(f"找不到文件: {input_path}")
    if input_path.suffix.lower() != ".blf":
        raise ValueError(f"输入不是 .blf 文件: {input_path}")

    if output_path is None:
        dst = input_path.with_suffix(".asc")
    elif output_path.exists() and output_path.is_dir():
        dst = output_path / (input_path.stem + ".asc")
    elif output_path.suffix.lower() == ".asc":
        dst = output_path
    else:
        dst = output_path / (input_path.stem + ".asc")
    return [(input_path, dst)]


def convert_one(src: Path, dst: Path) -> int:
    frames, start_timestamp = parse_blf(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    write_asc(dst, frames, start_timestamp)
    return len(frames)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="将 Vector BLF 日志转换为 ASC 格式")
    parser.add_argument("input", help="输入的 .blf 文件，或包含 .blf 的目录")
    parser.add_argument("output", nargs="?", help="输出的 .asc 文件或目录，默认与输入同名同目录")
    parser.add_argument("-o", "--output-file", dest="output_opt", help="同 output")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    src = Path(args.input)
    out = args.output_opt or args.output
    dst = Path(out) if out else None

    try:
        jobs = collect_jobs(src, dst)
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    ok = 0
    for in_file, out_file in jobs:
        try:
            n = convert_one(in_file, out_file)
        except Exception as exc:
            print(f"失败  {in_file}  ->  {exc}", file=sys.stderr)
            continue
        print(f"完成  {in_file}  ->  {out_file}  ({n} 帧)")
        ok += 1

    if ok == 0:
        return 1
    if ok < len(jobs):
        print(f"部分成功: {ok}/{len(jobs)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
