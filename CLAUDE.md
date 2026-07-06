# idea-system (旧 n8n_hms)

個人用アイデア管理システム。詳細な経緯は `docs/09_最終アーキテクチャ確定版.md` と
`docs/11_最終ロードマップ_サーバー機ClaudeCode版.md` を参照。
本ファイルは2026-07-06のPhase 5で運用実態に合わせて最終更新したもの。

## 厳守事項(スマホ/Remote Control経由の無人操作を前提とした制約)

- **このディレクトリ(`~/n8n_hms`)以外にあるファイルの変更・移動・削除は禁止**。
  `idea_management.db`はシンボリックリンクで実体が`~/Documents`にあるが、
  触れてよいのは通常のSQLite読み書き(INSERT/UPDATE/SELECT)のみ。
  ファイルそのものの移動・rename・削除・上書きコピーは行わない。
- 他のdocker コンテナ(nextcloud, immich, navidrome等、このプロジェクトと無関係なもの)
  には触れない。操作してよいのは`docker-compose.yml`に定義された`n8n`と`idea-api`のみ。
  `docker compose down`のような停止系コマンドも、明確な指示がない限り避ける
  (`restart`/`up`/`ps`/`logs`は許可済み)。
- `rm`/`mv`など破壊的操作は、このプロジェクト内の一時ファイルであっても
  自己判断で実行せず、必ず確認を挟む。`sudo`・`rm -rf`は設定上ブロック済み。
- 何か判断に迷ったら、実行せずに確認を求めること。スマホ経由で人が離席していても、
  この制約を優先する(利便性より安全側に倒す)。

## データ層(唯一の真実)

- `idea_management.db`(このディレクトリではシンボリックリンク)が実データ。
  実体は `/home/tsuyama/Documents/idea_management.db`。コピーを作らない。
- NocoDB(Docker、コンテナ名 `nocodb-idea-test`)がこのファイルを外部DBとして参照し、
  human向けのローカルUIを提供している。外部公開はしない。
- `idea_api.py` / `idea_api_server.py` からこのDBに直接アクセスできる。
  n8n経由(`idea-api`コンテナ、ポート非公開)でも同じデータに触れる。

## MVP対象外

- primitives / use_cases / embeddingによるマッチング機能はMVPスコープ外。
  テーブル自体は削除せず保持し、将来再開できる状態にしてある
  (GPUなし環境での負荷懸念と、埋め込みモデル選定の手間が理由)。

## 使わないもの(2026-07-05のPhase 0で後片付け済み)

- n8n WebhookのTailscale Funnel経由の外部公開 → 停止済み
- n8nの「MCP Server Trigger」ノード・instance-level MCP設定
  (`mcp.access.enabled`) → 無効化済み
- claude.aiのカスタムコネクタ経由でのn8n連携
- Google Driveをポーリング式の踏み台にする案

これらを復活させる場合は `docs/11_最終ロードマップ_サーバー機ClaudeCode版.md` の
「今回、明確に『やらない』と決めたことの一覧」を先に確認すること
(一度検証して不要と判断した経緯があるため)。

## 運用形態

サーバー機(このマシン)のtmuxセッション`idea-system`(作業ディレクトリ`~/n8n_hms`)で
Claude Codeを常駐させ、`/remote-control`でclaude.ai(ブラウザ)・Claudeモバイルアプリから
操作する。スリープ/サスペンドはsystemd側で完全に無効化済み(`sleep.target`等がmasked、
`logind.conf.d`でlid/idle/電源ボタンも`ignore`)。

常駐プロセスはクラッシュ自動再起動ループの中で動く:

```bash
tmux new -d -s idea-system -c /home/tsuyama/n8n_hms
tmux send-keys -t idea-system \
  "while true; do claude; echo '--- claude exited, restarting in 10s ---'; sleep 10; done" Enter
```

**運用上の注意**: `claude`プロセスが終了・クラッシュするたびに、ループが10秒後に新しい
`claude`を起動する。新しいプロセスは`/remote-control`のセッションURLが毎回変わるため、
再起動後は改めて`/remote-control`を実行してURLを取得し、スマホ側で開き直す必要がある
(自動では引き継がれない)。過去の会話はセッションIDで`~/.claude/projects/`配下に
保存されており、`claude --resume <ID>`でいつでも復元できる(ループ内では毎回新規起動
になるため、明示的に続きから始めたい場合はこの再開コマンドに差し替える)。

状態確認:
```bash
tmux ls                        # セッションが生きているか
tmux capture-pane -t idea-system -p   # 現在の画面を覗く(アタッチせず確認可能)
tmux attach -t idea-system     # 実際にアタッチ(抜けるときはCtrl+B → D)
```

## 権限設定(`.claude/settings.local.json`、gitignore対象)

スマホ/Remote Control経由の無人操作でも実用になるよう、以下は確認プロンプト無しで
自動許可している: `python3`, `sqlite3`, `git status/log/diff`(読み取り専用),
`docker compose ps/logs/restart/up`(このディレクトリのcompose対象=`n8n`と`idea-api`のみ),
`curl`。`sudo`と`rm -rf`は明示的にdenyで完全ブロック。これ以外の破壊的操作
(`rm`, `mv`など)は許可リストに入れていないため、その都度確認が入る
(意図的。上の「厳守事項」参照)。
