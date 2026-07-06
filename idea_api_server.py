#!/usr/bin/env python3
"""
idea_api_server.py — idea_api.py のロジックをHTTPサービス化したもの。
n8nコンテナにPythonを入れずに済むよう、サイドカーコンテナとしてこれを立てる。

起動:
  pip install flask
  python3 idea_api_server.py

環境変数:
  IDEA_DB_PATH: SQLiteファイルのパス(デフォルトはこのファイルと同じ階層のidea_management.db)
  PORT: 待ち受けポート(デフォルト5001)

エンドポイント(すべてPOST、JSONボディ):
  /add_idea /query_ideas /update_idea /query_relations
  /save_reference /query_references
  /add_primitive /add_use_case /query_primitives /query_use_cases
  /match_use_case_to_primitives /link_primitive_use_case
  /add_task /query_actionable_ideas

idea_api.py と同じディレクトリに置くこと(そこから関数を import する)。
"""

import os
import json
from flask import Flask, request, jsonify

import idea_api  # 同ディレクトリの idea_api.py から全コマンド関数を再利用

app = Flask(__name__)

# idea_api.COMMANDS は {command_name: function} の辞書。
# 各関数は payload(dict)を受け取り、resultのdictを返す。
# ここではHTTPのJSONボディをそのままpayloadとして渡すだけ。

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
