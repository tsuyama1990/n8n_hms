#!/usr/bin/env python3
"""
idea_management.db を /tank/idea-backups へバックアップする。
cron(月・木 深夜2時)から実行される想定。

単一ファイル(idea_management.db.bak)を毎回上書きする方式。
世代管理はこのスクリプトでは行わず、宛先データセットに設定した
sanoidのZFSスナップショット(autoprune)に完全に委ねる
(nas-phase7-idea-backups-setup.sh で設定済みの前提)。
"""

import sqlite3
import sys
from datetime import datetime

SRC_DB = "/home/tsuyama/n8n_hms/idea_management.db"
DEST_PATH = "/tank/idea-backups/idea_management.db.bak"


def main():
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        src = sqlite3.connect(SRC_DB)
        dst = sqlite3.connect(DEST_PATH)
        with dst:
            src.backup(dst)
        dst.close()
        src.close()
        print(f"[{ts}] backup ok -> {DEST_PATH}")
    except Exception as e:
        print(f"[{ts}] backup FAILED: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
