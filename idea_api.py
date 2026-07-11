#!/usr/bin/env python3
"""
idea_api.py — アイデア管理DB用の安全なCLIラッパー
n8nのExecute CommandノードからBase64エンコードされたJSONを受け取り、
パラメータバインディングでSQLiteを操作し、結果をJSONでstdoutに返す。

使い方:
  python3 idea_api.py add_idea <base64_json>
  python3 idea_api.py query_ideas <base64_json>
  python3 idea_api.py update_idea <base64_json>
  python3 idea_api.py query_relations <base64_json>

DBファイルのパスは環境変数 IDEA_DB_PATH で指定(未指定ならスクリプトと同じ
ディレクトリの idea_management.db を使う)。
"""

import sys
import json
import base64
import sqlite3
import os
from datetime import datetime

DB_PATH = os.environ.get(
    "IDEA_DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "idea_management.db")
)

VALID_STATUSES = {"未整理", "具体化中", "優先度確定", "実行中", "保留", "完了"}


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def decode_arg(raw_b64):
    if not raw_b64:
        return {}
    return json.loads(base64.b64decode(raw_b64).decode("utf-8"))


def output(obj):
    print(json.dumps(obj, ensure_ascii=False, default=str))


def cmd_add_idea(payload):
    """
    payload例:
    {
      "title": "...", "notes": "...", "category": "インフラ",
      "session_context": "...", "status": "未整理"  # 任意、省略時は未整理
    }
    """
    title = payload.get("title")
    if not title:
        return {"ok": False, "error": "title is required"}

    status = payload.get("status", "未整理")
    if status not in VALID_STATUSES:
        return {"ok": False, "error": f"invalid status: {status}"}

    conn = get_conn()
    cur = conn.cursor()

    # 簡易重複チェック(タイトル完全一致)
    cur.execute("SELECT display_id, title FROM ideas WHERE title = ?", (title,))
    existing = cur.fetchone()
    if existing:
        conn.close()
        return {
            "ok": False,
            "error": "duplicate_title",
            "existing": {"display_id": existing["display_id"], "title": existing["title"]}
        }

    cur.execute(
        """
        INSERT INTO ideas (title, notes, status, category, session_context, session_url)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            title,
            payload.get("notes"),
            status,
            payload.get("category"),
            payload.get("session_context"),
            payload.get("session_url"),
        ),
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.execute("SELECT display_id FROM ideas WHERE id = ?", (new_id,))
    display_id = cur.fetchone()["display_id"]
    conn.close()
    return {"ok": True, "display_id": display_id}


def cmd_query_ideas(payload):
    """
    payload例: {"status": "未整理", "category": "インフラ"}  # どちらも任意、省略で全件
    """
    conditions = []
    params = []
    if payload.get("status"):
        conditions.append("status = ?")
        params.append(payload["status"])
    if payload.get("category"):
        conditions.append("category = ?")
        params.append(payload["category"])
    if payload.get("display_id"):
        conditions.append("display_id = ?")
        params.append(payload["display_id"])

    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(f"""
        SELECT display_id, title, notes, status, category,
               impact, effort, confidence, priority_score,
               session_context, session_url, created_at, updated_at
        FROM ideas
        {where_clause}
        ORDER BY priority_score DESC NULLS LAST, id ASC
    """, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"ok": True, "count": len(rows), "ideas": rows}


def cmd_update_idea(payload):
    """
    payload例:
    {
      "display_id": "IDEA-0003",
      "status": "実行中",       # 任意
      "impact": 4, "effort": 2, "confidence": 3,  # 任意
      "notes": "本文を丸ごと置き換え",       # 任意、既存メモを上書き(notes_appendと同時指定不可)
      "notes_append": "追記したい内容"       # 任意、既存メモに追記(notesと同時指定不可)
    }
    """
    display_id = payload.get("display_id")
    if not display_id:
        return {"ok": False, "error": "display_id is required"}

    if "notes" in payload and "notes_append" in payload:
        return {"ok": False, "error": "notes and notes_append cannot be specified together"}

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id FROM ideas WHERE display_id = ?", (display_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return {"ok": False, "error": f"not found: {display_id}"}
    idea_id = row["id"]

    updates = []
    params = []
    applied_fields = []

    if "status" in payload:
        if payload["status"] not in VALID_STATUSES:
            conn.close()
            return {"ok": False, "error": f"invalid status: {payload['status']}"}
        updates.append("status = ?")
        params.append(payload["status"])
        applied_fields.append("status")

    for field in ("impact", "effort", "confidence", "category"):
        if field in payload:
            updates.append(f"{field} = ?")
            params.append(payload[field])
            applied_fields.append(field)

    if "notes" in payload:
        updates.append("notes = ?")
        params.append(payload["notes"])
        applied_fields.append("notes")

    if "notes_append" in payload:
        updates.append("notes = notes || ?")
        params.append("\n\n[追記 " + datetime.now().strftime("%Y-%m-%d") + "] " + payload["notes_append"])
        applied_fields.append("notes_append")

    if not updates:
        conn.close()
        return {"ok": False, "error": "no fields to update"}

    params.append(idea_id)
    cur.execute(f"UPDATE ideas SET {', '.join(updates)} WHERE id = ?", params)
    conn.commit()
    conn.close()
    return {"ok": True, "display_id": display_id, "updated_fields": applied_fields}


def cmd_query_relations(payload):
    """
    payload例: {"display_id": "IDEA-0002"}  # 省略で全件のリレーション一覧
    """
    conn = get_conn()
    cur = conn.cursor()

    if payload.get("display_id"):
        cur.execute("""
            SELECT i.display_id, i.title, r.relation_type, ri.display_id AS related_display_id, ri.title AS related_title
            FROM ideas i
            JOIN idea_relations r ON r.idea_id = i.id
            JOIN ideas ri ON ri.id = r.related_idea_id
            WHERE i.display_id = ?
        """, (payload["display_id"],))
    else:
        cur.execute("""
            SELECT i.display_id, i.title, r.relation_type, ri.display_id AS related_display_id, ri.title AS related_title
            FROM ideas i
            JOIN idea_relations r ON r.idea_id = i.id
            JOIN ideas ri ON ri.id = r.related_idea_id
        """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"ok": True, "count": len(rows), "relations": rows}


def cmd_save_reference(payload):
    """
    payload例:
    {
      "url": "https://example.com/paper.pdf",
      "idea_id": "IDEA-0002",   # 任意、紐づけたいアイデアがあれば
      "title": "参考資料のタイトル",  # 任意
      "notes": "何のための資料か"     # 任意
    }
    渡されたURLをダウンロードし、references/ フォルダに保存、
    ローカルパスをDBに記録する。
    """
    import urllib.request
    import re
    import hashlib

    url = payload.get("url")
    if not url:
        return {"ok": False, "error": "url is required"}

    idea_display_id = payload.get("idea_id")
    idea_db_id = None
    if idea_display_id:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT id FROM ideas WHERE display_id = ?", (idea_display_id,))
        row = cur.fetchone()
        conn.close()
        if not row:
            return {"ok": False, "error": f"idea not found: {idea_display_id}"}
        idea_db_id = row["id"]

    # 保存先フォルダ(スクリプトと同じ階層にreferences/)
    refs_dir = os.path.join(os.path.dirname(DB_PATH), "references")
    os.makedirs(refs_dir, exist_ok=True)

    # ファイル名生成: URLのハッシュ + 拡張子推定
    url_hash = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    guessed_ext = os.path.splitext(url.split("?")[0])[1]
    if not guessed_ext or len(guessed_ext) > 6:
        guessed_ext = ".html"
    filename = f"{url_hash}{guessed_ext}"
    local_path = os.path.join(refs_dir, filename)

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
        with open(local_path, "wb") as f:
            f.write(data)
    except Exception as e:
        return {"ok": False, "error": f"download failed: {e}"}

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO research_references (idea_id, url, local_path, title, notes)
        VALUES (?, ?, ?, ?, ?)
        """,
        (idea_db_id, url, local_path, payload.get("title"), payload.get("notes")),
    )
    conn.commit()
    ref_id = cur.lastrowid
    conn.close()

    return {"ok": True, "reference_id": ref_id, "local_path": local_path}


def cmd_query_references(payload):
    """
    payload例: {"idea_id": "IDEA-0002"}  # 省略で全件
    """
    conn = get_conn()
    cur = conn.cursor()
    if payload.get("idea_id"):
        cur.execute("""
            SELECT r.id, i.display_id AS idea_display_id, r.url, r.local_path,
                   r.title, r.notes, r.downloaded_at
            FROM research_references r
            LEFT JOIN ideas i ON i.id = r.idea_id
            WHERE i.display_id = ?
        """, (payload["idea_id"],))
    else:
        cur.execute("""
            SELECT r.id, i.display_id AS idea_display_id, r.url, r.local_path,
                   r.title, r.notes, r.downloaded_at
            FROM research_references r
            LEFT JOIN ideas i ON i.id = r.idea_id
        """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"ok": True, "count": len(rows), "references": rows}


def cmd_add_primitive(payload):
    """
    payload例: {"name":"WireGuard","category":"protocol","democratizes":"VPN通信",
                "constraints_note":"設定難易度","source_url":"...","embedding":[0.1,...]}
    """
    name = payload.get("name")
    category = payload.get("category")
    if not name or category not in {"protocol", "math_algo", "theory", "ux_pattern", "data_source"}:
        return {"ok": False, "error": "name and valid category are required"}

    embedding_json = json.dumps(payload["embedding"]) if payload.get("embedding") else None

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO primitives (name, category, democratizes, constraints_note, source_url, embedding)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (name, category, payload.get("democratizes"), payload.get("constraints_note"),
          payload.get("source_url"), embedding_json))
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return {"ok": True, "primitive_id": new_id}


def cmd_add_use_case(payload):
    """
    payload例: {"title":"ニュース監視で意思決定を早める","target_expert":"個人投資家",
                "pain_point":"...","notes":"...","embedding":[0.1,...]}
    """
    title = payload.get("title")
    if not title:
        return {"ok": False, "error": "title is required"}

    embedding_json = json.dumps(payload["embedding"]) if payload.get("embedding") else None

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO use_cases (title, target_expert, pain_point, notes, embedding)
        VALUES (?, ?, ?, ?, ?)
    """, (title, payload.get("target_expert"), payload.get("pain_point"),
          payload.get("notes"), embedding_json))
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return {"ok": True, "use_case_id": new_id}


def cmd_query_primitives(payload):
    conditions = []
    params = []
    if payload.get("category"):
        conditions.append("category = ?")
        params.append(payload["category"])
    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(f"""
        SELECT id, name, category, democratizes, constraints_note, source_url,
               (embedding IS NOT NULL) AS has_embedding, created_at
        FROM primitives {where_clause}
        ORDER BY id
    """, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"ok": True, "count": len(rows), "primitives": rows}


def cmd_query_use_cases(payload):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, title, target_expert, pain_point, notes,
               (embedding IS NOT NULL) AS has_embedding, created_at
        FROM use_cases
        ORDER BY id
    """)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"ok": True, "count": len(rows), "use_cases": rows}


def _cosine_similarity(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def cmd_match_use_case_to_primitives(payload):
    """
    payload例: {"use_case_id": 3, "top_k": 5}
    純Python実装(DuckDB/sqlite-vec不要)。数百〜数千件規模なら十分高速。
    """
    use_case_id = payload.get("use_case_id")
    top_k = payload.get("top_k", 5)
    if not use_case_id:
        return {"ok": False, "error": "use_case_id is required"}

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT embedding FROM use_cases WHERE id = ?", (use_case_id,))
    row = cur.fetchone()
    if not row or not row["embedding"]:
        conn.close()
        return {"ok": False, "error": "use_case not found or has no embedding"}
    target_vec = json.loads(row["embedding"])

    cur.execute("SELECT id, name, category, embedding FROM primitives WHERE embedding IS NOT NULL")
    candidates = []
    for r in cur.fetchall():
        vec = json.loads(r["embedding"])
        sim = _cosine_similarity(target_vec, vec)
        candidates.append({"primitive_id": r["id"], "name": r["name"], "category": r["category"], "similarity": round(sim, 4)})
    conn.close()

    candidates.sort(key=lambda x: x["similarity"], reverse=True)
    return {"ok": True, "use_case_id": use_case_id, "matches": candidates[:top_k]}


def cmd_link_primitive_use_case(payload):
    """
    payload例: {"primitive_id": 1, "use_case_id": 3, "similarity_score": 0.82,
                "match_source": "auto_search", "note": "..."}
    """
    primitive_id = payload.get("primitive_id")
    use_case_id = payload.get("use_case_id")
    if not primitive_id or not use_case_id:
        return {"ok": False, "error": "primitive_id and use_case_id are required"}

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT OR IGNORE INTO primitive_use_case_links
            (primitive_id, use_case_id, idea_id, similarity_score, match_source, note)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (primitive_id, use_case_id, payload.get("idea_id"),
          payload.get("similarity_score"), payload.get("match_source", "manual"), payload.get("note")))
    conn.commit()
    link_id = cur.lastrowid
    conn.close()
    return {"ok": True, "link_id": link_id}


def cmd_add_task(payload):
    idea_display_id = payload.get("idea_id")
    title = payload.get("title")
    if not idea_display_id or not title:
        return {"ok": False, "error": "idea_id and title are required"}

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id FROM ideas WHERE display_id = ?", (idea_display_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        return {"ok": False, "error": f"idea not found: {idea_display_id}"}

    cur.execute("""
        INSERT INTO tasks (idea_id, title, status, due_date)
        VALUES (?, ?, ?, ?)
    """, (row["id"], title, payload.get("status", "todo"), payload.get("due_date")))
    conn.commit()
    task_id = cur.lastrowid
    conn.close()
    return {"ok": True, "task_id": task_id}


def cmd_query_idea_tasks(payload):
    """
    payload例: {"idea_id": "IDEA-0002", "status": "todo"}  # どちらも任意、省略で全件
    idea_idはdisplay_id形式("IDEA-0002")。タスクの中身(タイトル・ステータス等)を返す、
    query_actionable_ideas(件数のみ)を補うための読み取り専用エンドポイント。
    """
    conditions = []
    params = []
    if payload.get("idea_id"):
        conditions.append("i.display_id = ?")
        params.append(payload["idea_id"])
    if payload.get("status"):
        conditions.append("t.status = ?")
        params.append(payload["status"])
    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(f"""
        SELECT t.id, i.display_id AS idea_id, t.title, t.status, t.due_date,
               t.hypothesis_id, t.result_summary, t.created_at, t.completed_at
        FROM tasks t
        JOIN ideas i ON i.id = t.idea_id
        {where_clause}
        ORDER BY t.id
    """, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"ok": True, "count": len(rows), "tasks": rows}


def cmd_query_actionable_ideas(payload):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM v_actionable_ideas")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"ok": True, "count": len(rows), "ideas": rows}


def cmd_query_pending_embeddings(payload):
    """
    payload: {}(引数なし)
    embeddingが未設定のprimitives/use_casesを返す。
    """
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id, name AS text, category FROM primitives WHERE embedding IS NULL")
    pending_primitives = [dict(r) for r in cur.fetchall()]
    cur.execute("SELECT id, title AS text, pain_point FROM use_cases WHERE embedding IS NULL")
    pending_use_cases = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {
        "ok": True,
        "pending_primitives": pending_primitives,
        "pending_use_cases": pending_use_cases,
        "count": len(pending_primitives) + len(pending_use_cases),
    }


def cmd_update_embedding(payload):
    """
    payload例: {"table": "primitives", "id": 1, "embedding": [0.1, -0.2, ...]}
    """
    table = payload.get("table")
    if table not in {"primitives", "use_cases"}:
        return {"ok": False, "error": f"invalid table: {table}"}

    row_id = payload.get("id")
    embedding = payload.get("embedding")
    if not row_id or embedding is None:
        return {"ok": False, "error": "id and embedding are required"}

    embedding_json = json.dumps(embedding)

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        f"UPDATE {table} SET embedding = ?, updated_at = datetime('now','localtime') WHERE id = ?",
        (embedding_json, row_id),
    )
    conn.commit()
    updated = cur.rowcount
    conn.close()

    if updated == 0:
        return {"ok": False, "error": f"not found: {table} id={row_id}"}
    return {"ok": True, "table": table, "id": row_id}


def cmd_query_table(payload):
    """
    payload例: {"table": "hypotheses", "where": {"status": "未着手"}, "limit": 50}
    どのテーブルにも専用query_XXXコマンドが無い場合の汎用フォールバック。
    where/limitは任意(省略でその他条件なし全件、limitデフォルト200)。
    table名・where句のカラム名は毎回sqlite_master/PRAGMA table_infoで実在確認して
    からSQL文字列に組み込む(固定リストではなく実スキーマ照合によるインジェクション対策。
    将来テーブルが増えても自動的に対応できる)。
    """
    table = payload.get("table")
    if not table:
        return {"ok": False, "error": "table is required"}

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )
    valid_tables = {r["name"] for r in cur.fetchall()}
    if table not in valid_tables:
        conn.close()
        return {"ok": False, "error": f"invalid table: {table}", "valid_tables": sorted(valid_tables)}

    cur.execute(f"PRAGMA table_info({table})")
    valid_columns = {r["name"] for r in cur.fetchall()}

    where = payload.get("where") or {}
    conditions = []
    params = []
    for col, val in where.items():
        if col not in valid_columns:
            conn.close()
            return {"ok": False, "error": f"invalid column: {col}"}
        conditions.append(f"{col} = ?")
        params.append(val)

    limit = payload.get("limit", 200)
    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.append(limit)
    cur.execute(f"SELECT * FROM {table} {where_clause} LIMIT ?", params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return {"ok": True, "table": table, "count": len(rows), "rows": rows}


COMMANDS = {
    "add_idea": cmd_add_idea,
    "query_ideas": cmd_query_ideas,
    "update_idea": cmd_update_idea,
    "query_relations": cmd_query_relations,
    "save_reference": cmd_save_reference,
    "query_references": cmd_query_references,
    "add_primitive": cmd_add_primitive,
    "add_use_case": cmd_add_use_case,
    "query_primitives": cmd_query_primitives,
    "query_use_cases": cmd_query_use_cases,
    "match_use_case_to_primitives": cmd_match_use_case_to_primitives,
    "link_primitive_use_case": cmd_link_primitive_use_case,
    "add_task": cmd_add_task,
    "query_idea_tasks": cmd_query_idea_tasks,
    "query_actionable_ideas": cmd_query_actionable_ideas,
    "query_pending_embeddings": cmd_query_pending_embeddings,
    "update_embedding": cmd_update_embedding,
    "query_table": cmd_query_table,
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        output({"ok": False, "error": f"usage: idea_api.py <{'|'.join(COMMANDS)}> <base64_json>"})
        sys.exit(1)

    command = sys.argv[1]
    raw_arg = sys.argv[2] if len(sys.argv) > 2 else ""

    try:
        payload = decode_arg(raw_arg)
    except Exception as e:
        output({"ok": False, "error": f"failed to decode payload: {e}"})
        sys.exit(1)

    try:
        result = COMMANDS[command](payload)
        output(result)
    except Exception as e:
        output({"ok": False, "error": str(e)})
        sys.exit(1)


if __name__ == "__main__":
    main()
