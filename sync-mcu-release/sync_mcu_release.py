"""Sync MCU packages listed on the Wuling release sheets into the local Release folders."""
import json
import os
import re
import subprocess
import sys
import zipfile
from datetime import datetime
from ftplib import FTP, error_perm
from urllib.parse import unquote, urlparse

SHEET_URL = "https://qtiu5p27dc.feishu.cn/sheets/UaDsshK5JhVBlftACCAcfmUUn0c"
LARK_CLI = r"C:\Users\jinchao.liu\AppData\Roaming\npm\lark-cli.cmd"
PROJECTS = (
    {"sheet_id": "qjOmuY", "name": "AD26APA01", "local": r"E:\AD26APA01_Release", "match": "/AD26APA01/"},
    {"sheet_id": "1we8Wt", "name": "AD26APA02", "local": r"E:\AD26APA02_Release", "match": "/AD26APA02/"},
    {"sheet_id": "4ApbPL", "name": "AD25APA04", "local": r"E:\AD25APA04_Release", "match": "AD25APA04"},
)


def log(msg):
    print("%s %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg), flush=True)


def sheet_ftp_dirs(project):
    work = os.path.join(os.environ.get("TEMP", "."), "relsync")
    os.makedirs(work, exist_ok=True)
    out_name = project["sheet_id"] + ".json"
    cmd = [
        LARK_CLI, "sheets", "+csv-get",
        "--url", SHEET_URL,
        "--sheet-id", project["sheet_id"],
        "--range", "A1:H300",
        "--as", "user",
        "--output-path", out_name,
    ]
    proc = subprocess.run(cmd, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "lark-cli failed")[:500])
    payload = json.load(open(os.path.join(work, out_name), encoding="utf-8"))
    if payload.get("has_more"):
        log("SYNC_WARN %s sheet truncated" % project["name"])
    text = payload.get("annotated_csv") or ""
    dirs = []
    seen = set()
    for raw in re.findall(r"ftp://[^\s,\"']+", text):
        if project["match"] not in raw:
            continue
        url = unquote(raw.rstrip("/"))
        name = url.split("/")[-1]
        if not name.startswith("APP[") or name in seen:
            continue
        seen.add(name)
        parsed = urlparse(url)
        dirs.append({
            "name": name,
            "host": parsed.hostname,
            "port": parsed.port or 21,
            "user": unquote(parsed.username or ""),
            "password": unquote(parsed.password or ""),
            "remote": unquote(parsed.path),
        })
    return dirs


def parse_list_line(line):
    parts = line.split(None, 8)
    if len(parts) < 9:
        return None
    name = parts[8]
    if name in (".", ".."):
        return None
    try:
        size = int(parts[4])
    except ValueError:
        size = None
    return line.startswith("d"), name, size


def list_dir(ftp, remote):
    lines = []
    ftp.cwd(remote)
    ftp.retrlines("LIST", lines.append)
    items = []
    for line in lines:
        parsed = parse_list_line(line)
        if parsed:
            items.append(parsed)
    return items


def download_file(ftp, remote_file, local_file, size):
    if os.path.isfile(local_file) and size is not None and os.path.getsize(local_file) == size:
        return False
    os.makedirs(os.path.dirname(local_file), exist_ok=True)
    tmp = local_file + ".part"
    with open(tmp, "wb") as handle:
        ftp.retrbinary("RETR " + remote_file, handle.write)
    os.replace(tmp, local_file)
    return True


def mirror(ftp, remote, local, downloaded):
    os.makedirs(local, exist_ok=True)
    for is_dir, name, size in list_dir(ftp, remote):
        remote_child = remote.rstrip("/") + "/" + name
        local_child = os.path.join(local, name)
        if is_dir:
            mirror(ftp, remote_child, local_child, downloaded)
            ftp.cwd(remote)
        elif download_file(ftp, remote_child, local_child, size):
            downloaded.append(local_child)


def unzip_mcu(app_dir, extracted):
    if not os.path.isdir(app_dir):
        return
    for name in os.listdir(app_dir):
        if not (name.startswith("MCU[") and name.lower().endswith(".zip")):
            continue
        dest = os.path.join(app_dir, name[:-4])
        if os.path.isfile(os.path.join(dest, "project_Merge.s19")):
            continue
        os.makedirs(dest, exist_ok=True)
        with zipfile.ZipFile(os.path.join(app_dir, name)) as archive:
            archive.extractall(dest)
        extracted.append(dest)


def connect(sample):
    ftp = FTP()
    ftp.connect(sample["host"], sample["port"], timeout=30)
    ftp.login(sample["user"], sample["password"])
    ftp.set_pasv(True)
    return ftp


def main():
    downloaded = []
    extracted = []
    skipped = []
    errors = []
    for project in PROJECTS:
        os.makedirs(project["local"], exist_ok=True)
        try:
            packages = sheet_ftp_dirs(project)
        except Exception as exc:
            errors.append(project["name"] + " sheet: " + str(exc))
            log("SYNC_ERROR sheet " + project["name"] + " " + str(exc))
            continue
        log("SYNC_PACKAGES %s %d" % (project["name"], len(packages)))
        if not packages:
            continue
        ftp = None
        try:
            ftp = connect(packages[0])
            for item in packages:
                local = os.path.join(project["local"], item["name"])
                try:
                    mirror(ftp, item["remote"], local, downloaded)
                except error_perm as exc:
                    message = str(exc)
                    if "550" in message:
                        skipped.append(item["name"])
                        log("SYNC_SKIP " + item["name"])
                    else:
                        errors.append(item["name"] + ": " + message)
                        log("SYNC_ERROR " + item["name"] + " " + message)
        except Exception as exc:
            errors.append(project["name"] + " ftp: " + str(exc))
            log("SYNC_ERROR ftp " + project["name"] + " " + str(exc))
        finally:
            if ftp is not None:
                try:
                    ftp.quit()
                except Exception:
                    pass
        for name in os.listdir(project["local"]):
            app_dir = os.path.join(project["local"], name)
            if name.startswith("APP[") and os.path.isdir(app_dir):
                try:
                    unzip_mcu(app_dir, extracted)
                except Exception as exc:
                    errors.append(name + " unzip: " + str(exc))
                    log("SYNC_ERROR unzip " + name + " " + str(exc))
    log("SYNC_DETAIL " + json.dumps({
        "downloaded_files": len(downloaded),
        "extracted": [os.path.basename(os.path.dirname(p)) + "/" + os.path.basename(p) for p in extracted],
        "skipped": skipped,
        "errors": errors,
    }, ensure_ascii=False))
    if not downloaded and not extracted and not errors:
        log("SYNC_IDLE")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
