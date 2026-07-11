#!/usr/bin/env python3
"""
Gmail(SMTP)経由でのメール送信の共通処理。raid_health_check.py(即時CRITICAL通知)と
raid_weekly_report.py(週次サマリー)の両方から使う。AIエージェントは関与しない。

環境変数(.env):
  GMAIL_APP_PASSWORD: 送信元(mr.ttomoyuki@gmail.com)のGoogleアプリパスワード
"""

import os
import smtplib
import ssl
from email.mime.text import MIMEText
from pathlib import Path

SENDER = "mr.ttomoyuki@gmail.com"
RECIPIENT = "mr.ttomoyuki@gmail.com"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465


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


def send_email(subject, body):
    load_env()
    password = os.environ.get("GMAIL_APP_PASSWORD")
    if not password:
        raise RuntimeError("GMAIL_APP_PASSWORD is not set in .env")

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = SENDER
    msg["To"] = RECIPIENT

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context) as server:
        server.login(SENDER, password)
        server.sendmail(SENDER, [RECIPIENT], msg.as_string())
