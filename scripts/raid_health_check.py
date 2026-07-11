#!/usr/bin/env python3
"""
ZFSプール(tank)とsmartdのジャーナルログを見て、RAID/ディスクの健全性を
raid_health_check.logに記録する。cronから定期実行される想定(sudo不要)。

- zpool status: プールの state と errors 行を確認
- journalctl -u smartmontools.service: 直近24時間分から、smartdの本物の異常系ログのみを抽出
  (Raw_Read_Error_Rate等の属性名に"Error"が含まれる定常ログは誤検知しないよう、
  "Failed SMART"等、実際の閾値超過・自己診断失敗パターンのみにマッチさせる)
"""

import subprocess
import re
import sys
from datetime import datetime

from mail_utils import send_email

POOL_NAME = "tank"
SMARTD_UNIT = "smartmontools.service"

# 定常的な属性値変化(Raw_Read_Error_Rate等)ではなく、実際の異常のみにマッチさせる
SMARTD_ALERT_PATTERN = re.compile(
    r"Failed SMART|self-assessment test result: FAILED|Warning via.*failed|self-test failed",
    re.IGNORECASE,
)


def check_zpool():
    try:
        result = subprocess.run(
            ["zpool", "status", POOL_NAME],
            capture_output=True, text=True, timeout=30,
        )
    except FileNotFoundError:
        return "WARN", "zpool コマンドが見つからない"

    if result.returncode != 0:
        return "CRITICAL", f"zpool status 実行失敗: {result.stderr.strip()}"

    output = result.stdout
    state_match = re.search(r"state:\s*(\S+)", output)
    errors_match = re.search(r"errors:\s*(.+)", output)
    state = state_match.group(1) if state_match else "UNKNOWN"
    errors_line = errors_match.group(1).strip() if errors_match else "UNKNOWN"

    if state != "ONLINE" or "No known data errors" not in errors_line:
        return "CRITICAL", f"pool={POOL_NAME} state={state} errors={errors_line}"
    return "OK", f"pool={POOL_NAME} state={state} errors={errors_line}"


def check_smartd():
    try:
        result = subprocess.run(
            ["journalctl", "-u", SMARTD_UNIT, "--since", "24 hours ago", "--no-pager"],
            capture_output=True, text=True, timeout=30,
        )
    except FileNotFoundError:
        return "WARN", "journalctl コマンドが見つからない"

    if result.returncode != 0:
        return "WARN", f"journalctl 実行失敗: {result.stderr.strip()}"

    alert_lines = [line for line in result.stdout.splitlines() if SMARTD_ALERT_PATTERN.search(line)]
    if alert_lines:
        summary = " / ".join(alert_lines[-5:])  # 直近5件まで
        return "WARN", f"smartd異常ログ{len(alert_lines)}件: {summary}"
    return "OK", "smartd異常ログなし(過去24時間)"


def main():
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    zpool_level, zpool_msg = check_zpool()
    smartd_level, smartd_msg = check_smartd()

    overall = "CRITICAL" if "CRITICAL" in (zpool_level, smartd_level) else (
        "WARN" if "WARN" in (zpool_level, smartd_level) else "OK"
    )

    line = f"[{timestamp}] {overall} zpool={zpool_level}({zpool_msg}) smartd={smartd_level}({smartd_msg})"
    print(line)

    if overall == "CRITICAL":
        try:
            send_email(f"[idea-system] RAID CRITICAL {timestamp}", line)
        except Exception as e:
            # メール送信の失敗でログ記録自体を失敗させない(週次レポートには載る)
            print(f"[{timestamp}] WARN 即時メール送信に失敗: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
