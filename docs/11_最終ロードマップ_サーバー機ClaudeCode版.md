# 最終ロードマップ — サーバー機 Claude Code + Remote Control 版
Version 1.0 / 2026-07-05

これまでの05・07・10番のロードマップ(n8n Webhook / MCP接続 / Tailscale Funnel経由)は、
本ドキュメントの方針(サーバー機のClaude Codeに一本化)に統合・置き換える。
過去ドキュメントは経緯として残すが、実行計画としてはこちらを正とする。

---

## 最終形の一枚絵

```
[サーバー機]
tmuxセッション(常駐) ─ claude起動 ─ CLAUDE.md自動読込
  │
  ├─ idea_management.db(SQLite、実データ)
  ├─ idea_api.py(直接import/実行)
  ├─ NocoDB(Docker、ローカルUI、human向け)
  └─ (primitives/use_cases/embedding系は MVP対象外、テーブルのみ保持)
        │
        └─ /remote-control で外部公開
              ├─ claude.ai/code(ブラウザ)
              └─ Claudeモバイルアプリ(スマホ)
```

**やらないことを先に確定**: n8n WebhookのTailscale Funnel外部公開、MCP Server
Trigger/インスタンスレベルMCP、claude.aiのカスタムコネクタ経由連携 ——
これらは全部不要になった。後片付けだけ行う(Phase 0参照)。

---

## Phase 0: 後片付け(今日の試行錯誤の残骸を安全にする)

- [x] Tailscale Funnelを停止する(`tailscale funnel off` 等、使ってたポート分)
- [x] `.env`の`N8N_WEBHOOK_TOKEN`をローテーション、または該当Credentialを削除
      (今日の会話に平文で貼ってしまった値が残っているため)
- [x] n8nの「MCP Server Trigger」ノード・「Instance-level MCP」設定を無効化
      (使わない機能を有効なままにしておかない)
- [ ] claude.ai側の「n8n」カスタムコネクタ設定が中途半端に残っていたら削除(手動確認)
- [x] `idea-api`コンテナは**外部公開ポートを持たない設定のままなら残置でよい**
      (n8n経由でなくてもClaude CodeからHTTP/直接import両方で使えるため)

Phase 0完了メモ(2026-07-05実施):
- Tailscale Funnelは`tailscale funnel off`で停止、`No serve config`を確認。
- `N8N_WEBHOOK_TOKEN`は新しいランダム値にローテーションしdocker-compose再起動で反映。
  旧トークンは他のコード・設定から参照されておらず安全に交換できた。
- n8nワークフロー(Idea Management API)にMCP Server Triggerノードは存在しなかった。
- n8nのsettingsテーブルに`mcp.access.enabled=true`が入っていたため`false`に変更
  (変更前に`database.sqlite.bak-before-mcp-disable`としてバックアップ済み)。
- idea-apiコンテナはdocker-compose.yml上も`ports:`未設定で外部公開なしを確認済み。

---

## Phase 1: サーバー機にファイルを揃える

配置場所は、既存のDocker compose一式(`n8n_hms`等)があるディレクトリ、または
そのすぐ隣の専用フォルダ(例: `~/idea-system/`)。

- [ ] `idea_management.db`(実データ、唯一の真実)
- [ ] `idea_api.py`
- [ ] `CLAUDE.md`(Phase 6で最終更新版に置き換える)
- [ ] `09_最終アーキテクチャ確定版.md`(参照用)
- [ ] 過去の`01`〜`10`番ドキュメント一式(経緯ログとして保持、削除しない)

**確認**: NocoDBがこの`idea_management.db`に外部DB接続として繋がっている状態を維持
(ローカルUIとしてそのまま使い続ける、Funnel公開はしない)

---

## Phase 2: tmux + Claude Codeの常駐化

```bash
# 名前つきtmuxセッションを作成
tmux new -s idea-system

# 作業ディレクトリに移動してClaude Code起動
cd ~/idea-system/
claude
```

- [ ] Claude Codeが起動したら、`CLAUDE.md`を読み込んでいるか確認
      (「このプロジェクトの内容を理解した?要約して」と聞いてみる)
- [ ] `idea_management.db`のテーブル一覧・件数を実際に見せてもらい、
      正しいファイルを見ていることを確認
- [ ] 一旦ここでデタッチ: `Ctrl+B` → `D`
- [ ] デタッチ後もプロセスが生きているか確認: `tmux ls`

---

## Phase 3: Remote Controlの有効化

```bash
tmux attach -t idea-system
```

再度Claude Codeのセッションに入り、

```
/remote-control
```

- [ ] QRコードまたはURLが表示されるか確認
- [ ] スマホのClaudeアプリでスキャン、接続できるか確認
- [ ] スマホ側から軽いテスト(「アイデア一覧見せて」)を投げて、
      サーバー機のセッションが応答するか確認
- [ ] 再度`Ctrl+B` → `D`でデタッチしても、Remote Controlの接続自体は
      維持されるか確認(接続はAnthropicのAPI経由でポーリングしているため、
      tmuxのデタッチ自体には影響されないはずだが、実機で確認しておく)

**プラン確認**: Remote Controlの利用可否はプラン(Pro/Max/Team/Enterprise)に
依存する可能性がある。使えなかった場合はここで止まらず、Phase 4以降は
「PCの前にいる時だけ使う」前提でいったん運用開始してよい。

---

## Phase 4: 持続性の補強(任意、まずはPhase 3で十分動くか見てから)

- [ ] サーバー機がスリープしない設定になっているか確認
      (Windowsなら電源設定、または`caffeinate`相当のツール)
- [ ] クラッシュ時の自動再起動が欲しければ、tmux内で
      `while true; do claude; sleep 10; done` のようなループ運用を検討
      (今回の利用頻度なら、まずは無しで様子を見てよい)

---

## Phase 5: CLAUDE.mdの最終更新

今日決まった以下の点を反映する:

- [ ] primitives/use_cases/embeddingマッチング機能は**MVP対象外**と明記
      (テーブル自体は削除せず保持、将来再開できる状態で保留)
- [ ] n8n Webhook/Tailscale Funnel/MCP関連は**使用しない**と明記
      (Phase 0で後片付け済み、CLAUDE.mdにも「復活させる場合の参照先」だけ残す)
- [ ] tmux常駐 + Remote Controlの運用方法を追記
- [ ] Docker(NocoDB等)への言及を、Funnel前提から「ローカルUIとしてのみ使う」に修正

---

## Phase 6: 運用開始

- [ ] しばらく(2週間程度)実際にこの構成で使ってみる
- [ ] 摩擦が出た点は`09_最終アーキテクチャ確定版.md`のイテレーションログ、
      または新規セクションに追記
- [ ] NAS復旧後は、`idea_management.db`のパスをNAS上に差し替えるだけで
      移行できる設計を維持(このロードマップの範囲では変更不要)

---

## 今回、明確に「やらない」と決めたことの一覧(振り返り用)

- n8n WebhookをTailscale Funnelで外部公開し、Claude(このチャット)から
  `web_fetch`で直接叩く運用 → ボット検出で頓挫、断念
- claude.aiのカスタムコネクタ経由でn8nのMCPサーバーに接続する運用 →
  claude.ai側がOAuthのみ対応、Bearerトークン方式に対応する欄が存在せず断念
- Google Driveをポーリング式の踏み台にする運用 → 検討はしたが、
  Remote Controlの方が根本解決になるため採用せず
- primitives/use_cases/embeddingによるマッチング機能 → GPUなし環境での
  負荷懸念、および安定した埋め込みモデル選定の手間から、MVPスコープ外に

これらは全部「間違い」ではなく、**検証した上で不要と判断できた選択肢**として
記録しておく価値がある。同じ検討を繰り返さないための記録。
