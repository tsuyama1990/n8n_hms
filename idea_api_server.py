#!/usr/bin/env python3
"""
idea_api_server.py — idea_api.py のロジックをHTTPサービス化したもの。
"""

import os
import json
from flask import Flask, request, jsonify

import idea_api  # 同ディレクトリの idea_api.py から全コマンド関数を再利用

app = Flask(__name__)

# 軽量なAPIキー認証(Tailnet内部通信とはいえ、複数端末からアクセス可能に
# なったため導入。IDEA_API_KEYが未設定の場合は認証をスキップする)
API_KEY = os.environ.get("IDEA_API_KEY", "")


@app.before_request
def check_api_key():
    if not API_KEY:
        return  # キー未設定なら認証スキップ(開発時・単一マシン利用向け)
    if request.path == "/health":
        return  # ヘルスチェックは認証不要
    provided = request.headers.get("X-API-Key", "")
    if provided != API_KEY:
        return jsonify({"ok": False, "error": "unauthorized"}), 401


def make_handler(command_name):
    func = idea_api.COMMANDS[command_name]

    def handler():
        payload = request.get_json(silent=True) or {}
        try:
            result = func(payload)
            status = 200 if result.get("ok") else 400
            return jsonify(result), status
        except Exception as e:
            return jsonify({"ok": False, "error": str(e)}), 500

    handler.__name__ = f"handler_{command_name}"
    return handler


for cmd_name in idea_api.COMMANDS:
    app.add_url_rule(f"/{cmd_name}", endpoint=cmd_name, view_func=make_handler(cmd_name), methods=["POST"])


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"ok": True, "db_path": idea_api.DB_PATH, "commands": list(idea_api.COMMANDS.keys())})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port)
