#!/bin/bash
# idea-system: DBバックアップ用ZFSデータセット作成 + Samba共有 + sanoid連携
#
# sudoが必要なため、Claude Codeではなく人間が一度だけ手動実行すること。
# (このスクリプト自体はClaude Codeが作成したが、実行はしていない)
#
# 実行後にできるもの:
#   - /tank/idea-backups (tsuyama所有、ZFSデータセット)
#   - Samba共有 [idea-backups] (他端末からもブラウズ可能、任意)
#   - sanoid.conf に軽量テンプレート追加(daily=30, monthly=6、frequently/hourlyなし)
#     → 世代管理はsanoidのautopruneに完全に任せる。バックアップ自体は
#       idea_management.db.bak という単一ファイルを上書きし続ける方式なので、
#       このディレクトリにファイルが積み上がることはない(履歴はZFSスナップショット側)

set -eu

echo "=== sudo認証(最初の1回だけパスワードを入力してください) ==="
sudo -v

echo
echo "=== ZFSデータセット作成 ==="
sudo zfs create tank/idea-backups
sudo chown tsuyama:tsuyama /tank/idea-backups
sudo chmod 750 /tank/idea-backups

echo
echo "=== Samba共有追加 ==="
sudo tee -a /etc/samba/smb.conf > /dev/null <<'CONF'

[idea-backups]
   comment = idea_management.db 世代管理バックアップ(sanoidスナップショット)
   path = /tank/idea-backups
   valid users = tsuyama
   read only = no
   browseable = yes
CONF
sudo systemctl reload smbd

echo
echo "=== sanoid.confに軽量テンプレート追加 ==="
sudo tee -a /etc/sanoid/sanoid.conf > /dev/null <<'CONF'

[tank/idea-backups]
    use_template = infrequent

[template_infrequent]
    frequently = 0
    hourly = 0
    daily = 30
    monthly = 6
    yearly = 0
    autosnap = yes
    autoprune = yes
CONF

echo
echo "=== sanoid動作確認(手動で1回実行) ==="
sudo sanoid --cron --verbose
zfs list -t snapshot -r tank/idea-backups 2>&1 || echo "(まだバックアップファイルが無いのでスナップショット無しは正常)"

echo
echo "完了。/tank/idea-backups が作成され、sanoidの世代管理対象になりました。"
echo "次回のcron実行(月・木 深夜2時)からバックアップが書き込まれます。"
