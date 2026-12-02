# 🇩🇪 DEUTSCHLAND DAILY — ドイツ最新事情マガジン

BREW DAILY と同じ仕組みで、毎朝7時にドイツのニュース6本を日本語でまとめ、
Webで公開し、購読者にメールで届けます。

- ジャンル：文化・ビール・教育・政治・哲学・ビジネス・科学・ライフ（毎日6ジャンルを選ぶ）
- 各記事に「編集部の考察 — 日独交流の視点」（岩手日独協会会長の視点。署名は編集部）
- 公開ページ：https://tsukasabbb.github.io/deutschland_daily/

## 毎朝の流れ

| 時刻(JST) | だれが | 何をする |
|---|---|---|
| 5:40 | クラウド定期タスク「DEUTSCHLAND DAILY 毎朝の号作成」 | Web検索で記事を集め、`docs/index.html` を今日の号に書き換えて `claude/issue-YYYYMMDD` ブランチに push |
| push 直後 | GitHub Actions（publish.yml） | 号の日付が今日か確かめて main に取り込み、7:00 まで待機 |
| 7:00 | GitHub Actions | `deutschland_daily.py --mail-only` でメール配信 → バックナンバー保存 → GitHub Pages 公開 |
| 7:20 | GitHub Actions（予備の cron） | 上が動かなかったときだけ配信（同日2回目は自動スキップ） |

## 最初に一度だけやること（ご本人の作業）

1. **GitHub に空のリポジトリ `deutschland_daily` を作る**（Public。README なし）→ このフォルダを push
2. **GitHub Pages を有効化**：Settings → Pages → Branch を `gh-pages` / `(root)`（初回の Actions 実行後に選べる）
3. **Secrets を登録**：Settings → Secrets and variables → Actions に、BREW DAILY と同じ値で
   - `GMAIL_ADDRESS` / `GMAIL_APP_PASSWORD`（送信元 Gmail とアプリパスワード）
   - `MAIL_RECIPIENTS`（購読者がまだいない間の宛先。カンマ区切り。まずは自分のアドレス）
   - `WORKER_URL` = `https://deutschland-daily-api.tsukasabbb.workers.dev`（手順4のあと）
   - `ADMIN_TOKEN`（手順4で決めた管理用トークン。BREW DAILY とは別の値を推奨）
4. **購読登録用の Cloudflare Worker を作る**（BREW DAILY とは別の購読者リスト）
   ```
   cd worker
   npx wrangler login
   npx wrangler kv namespace create SUBSCRIBERS   # 出てきた id を wrangler.toml に貼る
   npx wrangler secret put ADMIN_TOKEN
   npx wrangler deploy
   ```
   Worker ができるまでは `MAIL_RECIPIENTS` の宛先にだけ届きます。

## ファイル

| ファイル | 内容 |
|---|---|
| `docs/index.html` | 最新号（毎朝クラウドタスクが書き換える。最初は見本号） |
| `docs/archive/` | バックナンバー（Actions が自動保存） |
| `deutschland_daily.py` | メール配信スクリプト（日付が今日でない号は送らない） |
| `generate_archive.py` | バックナンバー一覧・検索ページの生成 |
| `subscribe.html` / `admin.html` | 購読登録ページ／購読者管理ページ |
| `worker/` | 購読者リストを保存する Cloudflare Worker |
| `output/mail_sent_log.json` | 配信記録（同日の重複配信防止） |
