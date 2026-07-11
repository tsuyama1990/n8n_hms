#!/usr/bin/env python3
"""
raid_health_check.logの直近7日分を集計し、週次サマリーをGmail経由(SMTP)で送信する。
cronから毎週日曜9時に実行される想定(sudo不要)。AIエージェントは関与しない、純粋な
ログ集計+SMTP送信のみのスクリプト。

環境変数(.env):
  GMAIL_APP_PASSWORD: 送信元(mr.ttomoyuki@gmail.com)のGoogleアプリパスワード
"""

import os
import re
import smtplib
import ssl
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from pathlib import Path

LOG_PATH = Path(__file__).parent / "raid_health_check.log"
SENDER = "mr.ttomoyuki@gmail.com"
RECIPIENT = "mr.ttomoyuki@gmail.com"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465
LOOKBACK_DAYS = 7

LINE_PATTERN = re.compile(
    r"^\[(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\] (?P<level>OK|WARN|CRITICAL) (?P<detail>.+)$"
)


def load_env():
    env_path = Path(__file__).parent.parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


def collect_entries():
    if not LOG_PATH.exists():
        return []
    cutoff = datetime.now() - timedelta(days=LOOKBACK_DAYS)
    entries = []
    for line in LOG_PATH.read_text().splitlines():
        m = LINE_PATTERN.match(line)
        if not m:
            continue
        ts = datetime.strptime(m.group("ts"), "%Y-%m-%d %H:%M:%S")
        if ts >= cutoff:
            entries.append((ts, m.group("level"), m.group("detail")))
    return entries


def build_summary(entries):
    period_start = (datetime.now() - timedelta(days=LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    period_end = datetime.now().strftime("%Y-%m-%d")

    if not entries:
        return (
            f"RAID/ディスク健全性 週次レポート ({period_start} 〜 {period_end})\n\n"
            "対象期間内のログ記録がありません(cronが動いていない、または集計対象期間より前の稼働の可能性)。"
        )

    counts = {"OK": 0, "WARN": 0, "CRITICAL": 0}
    incidents = []
    for ts, level, detail in entries:
        counts[level] = counts.get(level, 0) + 1
        if level != "OK":
            incidents.append(f"  [{ts.strftime('%Y-%m-%d %H:%M')}] {level}: {detail}")

    lines = [
        f"RAID/ディスク健全性 週次レポート ({period_start} 〜 {period_end})",
        "",
        f"チェック回数: {len(entries)}回",
        f"  OK: {counts['OK']}",
        f"  WARN: {counts['WARN']}",
        f"  CRITICAL: {counts['CRITICAL']}",
        "",
    ]

    if incidents:
        lines.append(f"異常検知({len(incidents)}件):")
        lines.extend(incidents)
    else:
        lines.append("この期間、異常は検知されませんでした。")

    return "\n".join(lines)


def send_email(body):
    password = os.environ.get("GMAIL_APP_PASSWORD")
    if not password:
        raise RuntimeError("GMAIL_APP_PASSWORD is not set in .env")

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = f"[idea-system] RAID週次レポート {datetime.now().strftime('%Y-%m-%d')}"
    msg["From"] = SENDER
    msg["To"] = RECIPIENT

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context) as server:
        server.login(SENDER, password)
        server.sendmail(SENDER, [RECIPIENT], msg.as_string())


def main():
    load_env()
    entries = collect_entries()
    summary = build_summary(entries)
    send_email(summary)
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] weekly report sent ({len(entries)} entries)")


if __name__ == "__main__":
    main()
