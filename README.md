# n8n_hms

n8n + Claude Code パイプライン。Deep Research → 要件定義 → repo作成 → Issue起票 → Claude Code Actionによる自動PR作成、までを一気通貫でつなぐ実験用リポジトリ。

進行状況・段階の定義は [docs/roadmap.md](docs/roadmap.md) を参照。

## ローカル開発 (Stage 1)

```bash
cp .env.example .env   # N8N_ENCRYPTION_KEY を openssl rand -hex 32 などで生成して設定
docker compose up -d
```

`http://localhost:5678` にアクセスしてn8nの初回セットアップ(オーナーアカウント作成)を行う。
Anthropic / Gemini のAPIキーは n8n の Credentials 画面から登録する(このリポジトリにはコミットしない)。

## Claude Code Action (Stage 2)

`.github/workflows/claude.yml` により、IssueまたはPRコメントに `@claude` と書くと Claude Code が起動しPRを作成する。
有効化には以下が必要:

1. このリポジトリに Claude Code GitHub App をインストール (`/install-github-app` をローカルのClaude Code CLIで実行)
2. リポジトリの Settings > Secrets and variables > Actions に `ANTHROPIC_API_KEY` を登録
