# idea-system (旧 n8n_hms)

個人用アイデア管理システム。詳細な経緯は `docs/09_最終アーキテクチャ確定版.md` と
`docs/11_最終ロードマップ_サーバー機ClaudeCode版.md` を参照。
本ファイルは2026-07-11に厳守事項節を更新(docker操作範囲の緩和)。

## 厳守事項(スマホ/Remote Control経由の無人操作を前提とした制約)

- **このディレクトリ(`~/n8n_hms`)以外にあるファイルの変更・移動・削除は禁止**。
  `idea_management.db`はシンボリックリンクで実体が`~/Documents`にあるが、
  触れてよいのは通常のSQLite読み書き(INSERT/UPDATE/SELECT)のみ。
  ファイルそのものの移動・rename・削除・上書きコピーは行わない。
  この制約は2026-07-11の見直し後も変更なし(下記docker操作の緩和とは独立)。
- **docker操作の対象コンテナ制限は2026-07-11に撤廃**(このホスト上の全コンテナに対し、
  `ps`/`logs`/`inspect`/`restart`/`up`/`exec`/`cp`等での調査・操作を許可)。
  従来は`n8n`/`idea-api`(このプロジェクトの`docker-compose.yml`定義分)のみに限定し、
  nextcloud/immich/navidrome等の無関係なコンテナには一切触れない方針だったが、
  他サービスのトラブル対応(例: Nextcloudの写真が見えない、等)を都度別セッションに
  切り出すのは非効率と判断し、本プロジェクトのセッションから直接対応してよいことにした。
  ただし以下は従来通り: `docker compose down`や`docker rm`/`docker volume rm`のような
  停止・削除系コマンドは、対象が本プロジェクト外のサービスの場合は特に、
  明確な指示がない限り自己判断で実行せず確認を挟む(他サービス・他ユーザーのデータへの
  影響が大きいため)。
- `rm`/`mv`など破壊的操作は、このプロジェクト内の一時ファイルであっても
  自己判断で実行せず、必ず確認を挟む。`sudo`・`rm -rf`は設定上ブロック済み。
- 何か判断に迷ったら、実行せずに確認を求めること。スマホ経由で人が離席していても、
  この制約を優先する(利便性より安全側に倒す)。

## よく使う操作(開発・運用コマンド)

- **idea_api.pyのコード変更を反映**: `docker compose up -d --build idea-api`
  (`Dockerfile.idea-api`が`COPY`でコードを焼き込む方式のため、`restart`だけでは
  古いコードのまま動き続ける。必ず`--build`を付ける)
- **エンドポイントの動作確認**:
  ```bash
  IDEA_API_KEY=$(grep '^IDEA_API_KEY=' .env | cut -d= -f2-)
  curl -s -X POST http://localhost:5001/<command> \
    -H "X-API-Key: $IDEA_API_KEY" -H "Content-Type: application/json" \
    -d '{...}'
  ```
  (`.env`を`source`する場合、`GMAIL_APP_PASSWORD`にスペースが含まれるためbashの
  単語分割で壊れる。上記のように`grep`で個別に取り出す方が安全)
- **DBに直接クエリ**: `sqlite3` CLIは未インストールのため`python3`の`sqlite3`モジュールを使う
  (`python3 -c "import sqlite3; conn = sqlite3.connect('idea_management.db'); ..."`)
- **全サービスの状態確認**: `docker compose ps`
- **ログ確認**: `docker compose logs <n8n|idea-api|datasette>`(このプロジェクトの
  compose対象)。それ以外のコンテナは`docker logs <container名>`
- **Datasette(DB閲覧、読み取り専用)**: `http://localhost:8001`
  (または`http://100.85.170.28:8001`)。独自メタデータを持たずSQLiteファイルを毎回
  直接スキャンするため、スキーマ変更後はリロードするだけで即反映される
  (NocoDB運用時代に問題になったスキーマ同期作業は不要)
- **n8n管理画面**: `http://localhost:5678`
- **cron管理下のスクリプト**: `scripts/`配下(RAID監視・DBバックアップ・
  `photo_camera_upload_sort.py`等)はClaude Codeセッションと独立してcronで動く。
  `crontab -l`で一覧確認。`photo_camera_upload_sort.py`のみ例外的に本プロジェクトの
  データ範囲外(`/tank/nextcloud-data`・`/tank/media-photos`、Nextcloud経由の写真自動
  仕分け)を扱うが、スクリプト本体はgit管理の都合上ここに置いている
- **他ディレクトリのClaude Codeセッションからもこのシステムの存在を認識できるよう**、
  `~/.claude/CLAUDE.md`(グローバル、全セッション共通)にこのDB/APIへの簡潔なポインタを
  2026-08-01に設置済み。本ファイルとは別物で、詳細はこちらが正(SSOT)

## データ層(唯一の真実)

- `idea_management.db`(このディレクトリではシンボリックリンク)が実データ。
  実体は `/home/tsuyama/Documents/idea_management.db`。コピーを作らない。
- `idea_api.py` / `idea_api_server.py` からこのDBに直接アクセスできる。
  n8n経由(`idea-api`コンテナ、ポート非公開)でも同じデータに触れる。
- human向けのローカルUIは2026-07-20時点でDatasette(`http://localhost:8001`、読み取り専用)。
  NocoDBは無料枠のスキーマ再スキャン機能が使えず10テーブルが不可視のままだったため廃止済み
  (コンテナ・ボリュームとも削除、`idea_management.db`自体は無傷)。過去にNocoDBの話が
  出てきても現存しない。

## idea_api.pyのアーキテクチャ(コマンド追加の仕組み)

- `idea_api.py`が全コマンドのロジック(`cmd_*`関数)を定義し、ファイル末尾の`COMMANDS`辞書
  (`{コマンド名: 関数}`)に登録する。`idea_api_server.py`はこの`COMMANDS`辞書をループして
  `/<コマンド名>`にFlaskルートを自動登録するだけで、新規コマンド追加時に
  `idea_api_server.py`側の変更は不要。
- 汎用フォールバック`query_table`が存在する(`{"table": ..., "where": {...}, "limit": ...}`)。
  テーブル名・カラム名は毎回`sqlite_master`/`PRAGMA table_info`で実スキーマと照合してから
  SQL文字列に組み込むため、専用の`query_XXX`が無いテーブルでも読み取れる
  (固定リストではないため将来テーブルが増えても自動対応)。
- n8nのwebhookは`add-idea`/`query-ideas`/`update-idea`/`query-relations`/
  `save-reference`/`query-references`の6エンドポイントのみ手動でワークフローに登録済み。
  それ以外の`COMMANDS`(`query_table`含む)はn8n webhook経由では呼べず、`idea-api`への
  直接HTTPリクエストのみで到達可能。

## primitives / use_cases / embeddingマッチング(2026-07-07更新)

- 当初GPUなしサーバーでの負荷懸念によりMVP対象外としていたが、GPUデスクトップを
  pull型キューで連携する設計(`embed_worker.py`、Qwen/Qwen3-Embedding-0.6B)により復活。
  書き込み担当は`embed_worker.py`経由のみ(`primitives.embedding` / `use_cases.embedding`
  を他から直接更新しない)。
- `idea-api`側に`query_pending_embeddings` / `update_embedding`実装済み・動作確認済み。
  `embed_worker.py`自体は未実装(GPUデスクトップ側でこれから)。
- 現状`primitives`24件・`use_cases`3件が存在し、全件embedding入り(作成日2026-07-05)だが、
  `embed_worker.py`実装前のデータのため出所・計算モデルが不明。本番データか検証用ダミーか
  含めて要棚卸し(`idea_management.db`の`tasks`テーブル、IDEA-0002配下に追跡タスクあり)。

## 仮説駆動PDCA管理(別ワークフロー、2026-07-11に文書化)

`idea_management.db`には、本ファイルが元々想定していたテーブル群
(`ideas`/`idea_relations`/`research_references`/`checklist_scores`/`gtm_channels`/
`gtm_log`/`tasks`/`reviews`/`primitives`/`use_cases`/`primitive_use_case_links`)に加えて、
**別ワークフロー(仮説駆動PDCA管理)がSSOTとして同じDBファイルを共有**している。

- 対象テーブル: `projects` / `questions` / `hypotheses` / `evidence` / `insights` /
  `synthesis_sessions`(+ ビュー`hypothesis_surprise_summary`)。`tasks`にも
  `hypothesis_id` / `result_summary` / `result_data`列が追加済み(タスクが仮説検証の
  一環である場合に紐付ける用途、通常のTODOとしての利用と併存)。
- スキーマの出典: `handoff/inbox`経由で届いた`idea_db_schema_extension_hypothesis_pdca.md`
  (設計)・`schema_migration_report_hypothesis_pdca.md`(実行報告、2026-07-07 21:17実行)。
  実データはClaude Codeセッションからの直接SQLで投入されている。専用のadd/update系
  COMMANDSは今も存在しないが、2026-07-20に追加した汎用`query_table`経由で読み取りは可能
  (下記「idea_api.pyのアーキテクチャ」節参照)。
- `checklist_scores`との役割分担: 元々は人間がNocoDB UIで直接入力する窓口としてのみ
  存在する設計だったが、NocoDBは2026-07-20時点で廃止済み(上記「データ層」節参照)。
  現状`checklist_scores`への書き込み手段はどこにも存在しない(読み取りは`query_table`で
  可能)。0件なのは「使われなくなった」のではなく、入力窓口自体が失われたまま放置されている
  状態。書き込み窓口を復活させるかは未検討。
- embedding形式: `hypotheses.embedding` / `insights.embedding`は元々BLOBで作成されたが、
  2026-07-11のテーブル再作成でTEXT(JSON文字列)に統一した(`primitives.embedding` /
  `use_cases.embedding`と同じ形式)。統一時点で両カラムとも全行NULL(未投入)だったため、
  データ変換は発生していない。将来`embed_worker.py`の対象をhypotheses/insightsにも
  拡張する可能性があり、その際に形式差異で困らないようにする狙い。
- コンテンツ化優先度スコアリング(2026-07-12追加): `hypotheses`に`impact`/`effort`/
  `confidence`(いずれもINTEGER、1-5)・`tags`(JSON)・`priority_score`
  (`ideas.priority_score`と同じ生成列、`impact*confidence/effort`)を追加。
  **既存の`prior_confidence`(0-1、検証前の主観確信度)とは別軸**であることに注意
  (`confidence`は「note記事等コンテンツ化する優先度」の1-5評価で、`prior_confidence`は
  「仮説が真である確信度」)。名前が紛らわしいが意図的に別カラム。Paper-to-Codeシリーズ
  (`paper_to_code_2026`)の①〜⑪全件に投入済み。`tags`には`{"integration_candidate": true}`
  のようなフラグを持たせる想定(insights.tagsの文字列配列とは異なりJSONオブジェクト形式)。

## 使わないもの(2026-07-05のPhase 0で後片付け済み)

- n8n WebhookのTailscale Funnel経由の外部公開 → 停止済み
- n8nの「MCP Server Trigger」ノード・instance-level MCP設定
  (`mcp.access.enabled`) → 無効化済み
- claude.aiのカスタムコネクタ経由でのn8n連携
- Google Driveをポーリング式の踏み台にする案

これらを復活させる場合は `docs/11_最終ロードマップ_サーバー機ClaudeCode版.md` の
「今回、明確に『やらない』と決めたことの一覧」を先に確認すること
(一度検証して不要と判断した経緯があるため)。

**注意**: 「Google Driveをポーリング式の踏み台にする案」を却下したのと、下記の
「ドキュメント受け渡し」節で使っているGoogle Drive経由のhandoffは別物。
却下したのはn8n等が自動でDriveを監視して能動的に取り込む方式。採用したのは、
人間(またはチャット側のClaude)が「置いたよ」と伝えてから`rclone copy`を
明示的に叩く、能動的・都度実行型のやり取り。自動ポーリングは今後も導入しない。

## 運用形態

サーバー機(このマシン)のtmuxセッション`idea-system`(作業ディレクトリ`~/n8n_hms`)で
Claude Codeを常駐させ、`/remote-control`でclaude.ai(ブラウザ)・Claudeモバイルアプリから
操作する。スリープ/サスペンドはsystemd側で完全に無効化済み(`sleep.target`等がmasked、
`logind.conf.d`でlid/idle/電源ボタンも`ignore`)。

常駐プロセスはクラッシュ自動再起動ループの中で動く:

```bash
tmux new -d -s idea-system -c /home/tsuyama/n8n_hms
tmux send-keys -t idea-system \
  "while true; do claude --remote-control; echo '--- claude exited, restarting in 10s ---'; sleep 10; done" Enter
```

`claude --remote-control`(素の`claude`ではない)を使うことで、起動直後から手動で
`/remote-control`を打たなくてもRemote Controlが有効な状態で立ち上がる
(2026-07-08確認、CLIヘルプに`--remote-control [name]`オプションあり)。

**OSリブート対応(2026-07-08追加)**: 上記のループはClaude Codeプロセスのクラッシュには
対応するが、マシン自体の再起動には対応しない(tmuxサーバーごと消える)。これに対応する
ため、`~/.config/systemd/user/idea-system.service`(user unit、`default.target`に
`enable`済み)が上と同じ`tmux new -d`コマンド(`claude --remote-control`版)を起動時に
実行する。あわせて`loginctl enable-linger tsuyama`を実行済みのため、ユーザーが
未ログインの状態でも起動時にuser serviceが立ち上がる。

**注意**: `--remote-control`を使ってもセッションURL自体は起動のたびに変わる
(セッションが毎回新規のため)。自動化できるのは「URLが表示された状態まで持っていく」
ところまでで、リブートやクラッシュ再起動のたびに`tmux capture-pane -t idea-system -p`
または`tmux attach`で新しいURLを確認し、スマホ側で開き直す作業自体は引き続き必要。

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

## ドキュメント受け渡し(Google Drive経由、Phase 6で導入)

**背景**: claude.ai(チャット側)が生成するダウンロードリンクは認証前提の一時URLで、
このサーバーの`curl`/`wget`から安定して取得できる保証がない。検証済みの経路として
Google Driveを踏み台にする(自動ポーリングではなく、都度・能動的な取り込み)。

- Google Drive側: `handoff/inbox/`(チャット側のClaudeがファイルを置く場所)と
  `handoff/processed/`(取り込み後、必要なら手動で移動する置き場)を用意済み。
- サーバー側: `~/n8n_hms/inbox/`が受け皿(gitignore対象、常に空が正常)。
- rcloneのリモート名は`gdrive`(`rclone config`で人間が対話的にOAuth認可、初回のみ。
  サーバーにブラウザが無いため、コンソールに出るURLをスマホ等他端末で開いて認可する
  ヘッドレスフローを使う)。
- 取り込み手順: 「`handoff/inbox`にファイルを置いたので取り込んで」と言われたら
  `rclone copy gdrive:handoff/inbox/ /home/tsuyama/n8n_hms/inbox/`を実行→内容を確認→
  取り込み終わったファイルは`rm /home/tsuyama/n8n_hms/inbox/<file>`で削除してよい
  (このパスに限り確認不要で自動承認、下記「権限設定」参照)。
  Drive側の`handoff/inbox/`の元ファイルは`rclone copy`では消えない(移動ではなくコピー)。

## 運用パターン(2026-07-06追記)

このチャット(claude.ai)とこのセッションは別々の会話であり、ユーザーが
人力で中継する。中継される指示は`【Claude Codeへの指示】`ブロックの中身が
そのまま該当する。

- 短い指示はそのままコピペで届く(パターンA)
- 「handoff/inboxを確認して取り込んで」という指示を受けたら、既存の
  ドキュメント受け渡し手順(本ファイル内「ドキュメント受け渡し」節)に従う
  (パターンB)

詳細は`docs/12_運用パターン_伝書バト方式.md`参照。

## 権限設定(`.claude/settings.local.json`、gitignore対象)

スマホ/Remote Control経由の無人操作でも実用になるよう、以下は確認プロンプト無しで
自動許可している: `python3`, `sqlite3`, `git status/log/diff`(読み取り専用),
`docker compose ps/logs/restart/up`(このディレクトリのcompose対象=`n8n`と`idea-api`のみ)、
および2026-07-11の緩和後は`docker ps/logs/inspect/restart/exec/cp`等をホスト上の
全コンテナに対して許可(対象コンテナ制限を撤廃。上の「厳守事項」参照)、
`curl`、`rclone copy gdrive:handoff/inbox/ → ~/n8n_hms/inbox/`とその`lsf`(一覧確認)、
`rm ~/n8n_hms/inbox/*`(このinbox配下限定、ユーザー了承済み)。
`sudo`と`rm -rf`は明示的にdenyで完全ブロック。`docker rm`/`docker volume rm`/
`docker compose down`等の停止・削除系、および上記以外の破壊的操作
(inbox以外への`rm`, `mv`など)は許可リストに入れていないため、その都度確認が入る
(意図的。上の「厳守事項」参照)。
