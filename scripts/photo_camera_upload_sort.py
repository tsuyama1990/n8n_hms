#!/usr/bin/env python3
"""
Nextcloudの自動アップロード先(CameraUploads)に溜まった写真を、
/tank/media-photos配下の年月(YYMM__)フォルダに仕分ける。cronから定期実行される想定。

既存アーカイブの実際の命名規則(例: 2605__ = 2026年5月)に合わせてYYMM__形式を使う
(旧scripts/photo_classifier/nextcloud.pyはYYMMDD__だったが、実際のフォルダ名と
不一致だったため踏襲しない)。

仕分け後、Nextcloudのファイルインデックスを更新する
(CameraUploads側=ファイル移動を反映、/Photos外部ストレージ側=新規ファイルを反映)。
"""

import os
import shutil
import subprocess
import sys
from datetime import datetime

SOURCE_DIR = "/tank/nextcloud-data/tsuyama/files/CameraUploads"
DEST_ROOT = "/tank/media-photos"
NEXTCLOUD_CONTAINER = "nextcloud-nextcloud-1"


def sort_files():
    if not os.path.isdir(SOURCE_DIR):
        print(f"source dir not found: {SOURCE_DIR}", file=sys.stderr)
        return 0

    moved = 0
    for filename in os.listdir(SOURCE_DIR):
        src_path = os.path.join(SOURCE_DIR, filename)
        if os.path.isdir(src_path) or filename.startswith("."):
            continue

        mtime = os.path.getmtime(src_path)
        date_str = datetime.fromtimestamp(mtime).strftime("%y%m__")
        target_dir = os.path.join(DEST_ROOT, date_str)
        os.makedirs(target_dir, exist_ok=True)

        dest_path = os.path.join(target_dir, filename)
        try:
            shutil.move(src_path, dest_path)
            moved += 1
            print(f"sorted: {filename} -> {date_str}")
        except Exception as e:
            print(f"error moving {filename}: {e}", file=sys.stderr)

    return moved


def rescan_nextcloud():
    for path in ("tsuyama/files/CameraUploads", "tsuyama/files/Photos"):
        subprocess.run(
            ["docker", "exec", "-u", "www-data", NEXTCLOUD_CONTAINER,
             "php", "occ", "files:scan", f"--path={path}"],
            check=False,
        )


def main():
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    moved = sort_files()
    if moved:
        rescan_nextcloud()
    print(f"[{ts}] photo_camera_upload_sort: {moved} file(s) sorted")


if __name__ == "__main__":
    main()
