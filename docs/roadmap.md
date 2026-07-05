# n8n + Claude Code パイプライン ロードマップ
Version 1.0 / 2026-07-04

前提: NAS復旧を待たずに進められる部分から着手する。
NAS依存部分(SQLiteの本番パス接続)だけを最後に差し替える設計にする。

---

## Stage 1: ローカル環境でn8nを動かす(NAS復旧を待たない)

**やること**
- 手元PCにDocker Composeでn8nを起動
- ブラウザで `localhost:5678` にアクセスできることを確認
- n8n内でAnthropic API / Gemini APIの認証情報(APIキー)を登録

**完了条件**: n8nが起動し、簡単なテストワークフロー(例: 手動トリガー→HTTPリクエスト→結果表示)が動く

---

## Stage 2: GitHub側の準備(NASと無関係、並行可能)

**やること**
- Claude Code CLIをインストール済みの端末で `/install-github-app` を実行し、
  Claude Code GitHub Appを対象リポジトリ(または組織)にインストール
- テスト用のGitHubリポジトリを1つ作成(本番前の実験場) → `tsuyama1990/n8n_hms`
- Claude Code Actionのワークフローyamlをリポジトリに追加(`.github/workflows/claude.yml`)
  - 最初は「自動モード」ではなく「Issueに@claudeと書いたら起動」の
    手動トリガー形式でテストする方が安全
- 実際にIssueを立てて、Claude Codeが反応しPRを作るところまで確認

**完了条件**: 手動でIssueを立てると、Claude CodeがPRを自動作成する状態

---

## Stage 3: n8nワークフローの設計(ローカルSQLite仮パスで検証)

**やること**
- n8n上に以下のノードを順に構築:
  1. トリガー(手動 or Webhook)
  2. HTTPリクエスト → Claude/Gemini API(Deep Research用プロンプト)
  3. Execute Command / SQLiteノード → ローカルの `idea_management.db`(仮パス)に
     research結果を書き込み(新しいテーブル `project_research` を追加する形でよい)
  4. HTTPリクエスト → Claude/Gemini API(要件定義への整形)
  5. SQLite書き込み → `project_requirements` テーブルへ
  6. GitHubノード → リポジトリ作成 + README/CLAUDE.mdとして要件定義をpush
  7. GitHubノード → Issue作成(実装依頼として要件定義を本文に含める)

**完了条件**: 手動トリガーで1〜7が通しで動き、GitHub上にIssueが立つところまで確認
(この時点ではSQLiteパスはローカルの仮ファイルでOK)

---

## Stage 4: Stage 2とStage 3の接続

**やること**
- Stage 3で作られたIssueをトリガーに、Stage 2で設定したClaude Code Actionが
  自動的にPRを作成するか確認
- 自動モード(Issueが立ったら即実行)に切り替えるかは、コスト・安全性を見て判断
  (最初は手動確認を挟む運用を推奨)

**完了条件**: n8nのトリガー1つで、Research → 要件定義 → repo作成 → Issue → PR作成
までが一気通貫で動く

---

## Stage 5: NAS復旧後の切り替え(NAS依存部分)

**やること**
- SQLiteファイル(`idea_management.db`)をNAS上の本番パスに配置
- n8nのSQLite/Execute CommandノードのパスをNAS上のパスに差し替え
- n8n自体もDocker ComposeごとNAS上に移設(Nextcloudと共存させる)
- ローカルPC上のn8nは停止、NAS上のn8nをメイン運用に切り替え

**完了条件**: NAS上のn8nから、NAS上のSQLiteファイルに正しく読み書きできる

---

## Stage 6: 運用開始・微調整フェーズ

**やること**
- 実際に1つ、小さめの個人開発ネタでパイプライン全体を通してみる
  (Deep Research → 要件定義 → repo作成 → Claude Code実装 → PR確認)
- コスト・トークン使用量を確認し、`--max-turns` 等で歯止めを調整
- 権限周り(Claude Codeがどこまで自動でマージしていいか等)を最終確認
- 運用ルールドキュメントのイテレーションログに結果を記録

---

## 全体の進行イメージ

```
[今週]        Stage 1, 2 を並行着手(NAS復旧待たず)
[NAS復旧まで]  Stage 3, 4 をローカル仮パスで検証
[NAS復旧後]    Stage 5 でパス差し替え・NAS移設
[その後]       Stage 6 で実運用テスト → 微調整
```

## 依存関係まとめ

| Stage | NAS復旧が必要? |
|---|---|
| 1: n8nローカル起動 | 不要 |
| 2: GitHub Actions設定 | 不要 |
| 3: ワークフロー設計(仮パス) | 不要 |
| 4: 接続確認 | 不要 |
| 5: NAS切り替え | **必要**(ここがボトルネック) |
| 6: 運用開始 | 5完了後 |

つまりStage 1〜4は全部今すぐ着手可能。NAS復旧はStage 5の一点だけで待たれる形になる。
