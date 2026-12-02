"""
DEUTSCHLAND DAILY - ドイツ最新事情マガジン（日独交流の視点から）

記事の収集・執筆は毎朝のクラウド定期タスク（Claude）が行い、docs/index.html に
その日の号を書いて main に push する。このスクリプトはその号をメール配信するだけ。

  python deutschland_daily.py --mail-only          今日の号を配信（同日2回目以降はスキップ）
  python deutschland_daily.py --mail-only --force-resend   同日でも強制再送

BREW DAILY（brew_daily/brew_magazine.py）の配信部分と同じ仕組み。
"""

import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)
DOCS_INDEX = BASE_DIR / "docs" / "index.html"

# 同じ号を同日中に複数回配信しないための記録。ワークフローがコミット・pushする。
MAIL_LOG_FILE = OUTPUT_DIR / "mail_sent_log.json"

SITE_URL = "https://tsukasabbb.github.io/deutschland_daily/"
MAG_NAME = "DEUTSCHLAND DAILY"


def jst_now() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=9)


def _load_mail_log() -> dict:
    if MAIL_LOG_FILE.exists():
        try:
            return json.loads(MAIL_LOG_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _record_mail_sent(date_label: str, sent_count: int, recipient_count: int) -> None:
    MAIL_LOG_FILE.write_text(
        json.dumps(
            {
                "last_sent_date_label": date_label,
                "sent_at_jst": jst_now().strftime("%Y-%m-%d %H:%M:%S"),
                "sent_count": sent_count,
                "recipient_count": recipient_count,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _prepare_html_for_email(html: str) -> str:
    """Outlook 等向けに var(--xxx) と background ショートハンドをインラインで展開する。"""
    css_vars: dict[str, str] = {}
    root_m = re.search(r":root\s*\{([^}]+)\}", html, re.DOTALL)
    if root_m:
        for vm in re.finditer(r"--([a-z0-9-]+)\s*:\s*([^;]+);", root_m.group(1)):
            css_vars[vm.group(1)] = vm.group(2).strip()

    def expand_style(style: str) -> str:
        style = re.sub(r"var\(--([a-z0-9-]+)\)", lambda m: css_vars.get(m.group(1), m.group(0)), style)
        style = re.sub(
            r"(?<![a-z-])background\s*:\s*(?!url|linear-gradient|radial-gradient)([^;]+);",
            lambda m: f"background-color:{m.group(1)};",
            style,
        )
        return style

    return re.sub(r'style="([^"]*)"', lambda m: f'style="{expand_style(m.group(1))}"', html)


def send_today_mail_from_docs() -> None:
    """docs/index.html を今日の号として配信する。日付が今日（JST）でなければ中止する。"""
    if not DOCS_INDEX.exists():
        print(f"❌ エラー: {DOCS_INDEX} が見つかりません")
        sys.exit(1)

    html = DOCS_INDEX.read_text(encoding="utf-8")
    m = re.search(r"<title>.*?[—\-]\s*(.+?)</title>", html)
    date_str = m.group(1).strip() if m else None

    now = jst_now()
    today_label = f"{now.year}年{now.month}月{now.day}日"  # ゼロ埋めしない
    dm = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", html)
    content_label = f"{dm.group(1)}年{int(dm.group(2))}月{int(dm.group(3))}日" if dm else None

    if not dm or content_label != today_label:
        print(f"❌ エラー: docs/index.html の日付（{content_label or '不明'}）が本日（{today_label}, JST）と一致しません。")
        print("   古い号や見本号を誤って配信しないよう、メール送信を中止します。")
        sys.exit(1)

    mail_log = _load_mail_log()
    if "--force-resend" not in sys.argv and mail_log.get("last_sent_date_label") == content_label:
        print(f"📬 {content_label}号は {mail_log.get('sent_at_jst', '―')}（JST）に配信済みのためスキップします。")
        return

    print(f"📬 docs/index.html（{date_str or today_label}号）を配信します")
    sent, total = send_email(_prepare_html_for_email(html), date_str or today_label)
    if sent > 0:
        _record_mail_sent(content_label, sent, total)


def send_email(html: str, date_str: str) -> tuple[int, int]:
    """1件ずつ個別に送る（受信者同士にアドレスが見えないように）。戻り値: (送信成功数, 宛先数)"""
    import smtplib
    import urllib.request
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText

    # スマホからの貼り付けで混ざりやすい前後の改行・空白（全角含む）を除く。
    # アプリパスワードは「abcd efgh ijkl mnop」のような区切りの空白も除く。
    gmail_address = re.sub(r"\s", "", os.environ.get("GMAIL_ADDRESS") or "")
    gmail_password = re.sub(r"\s", "", os.environ.get("GMAIL_APP_PASSWORD") or "")
    if not gmail_address or not gmail_password:
        print("📧 メール設定なし（スキップ）")
        return 0, 0
    # 値そのものは出さず、形がおかしくないかだけ表示する
    print(
        f"  🔎 設定チェック: GMAIL_ADDRESS は @{'あり' if '@' in gmail_address else 'なし'}・"
        f"{'半角のみ' if gmail_address.isascii() else '全角文字あり'}／"
        f"GMAIL_APP_PASSWORD は {len(gmail_password)}文字・"
        f"{'英字のみ' if gmail_password.isascii() and gmail_password.isalpha() else '英字以外を含む'}"
        "（正しくは16文字・英字のみ）"
    )

    recipients: list[str] = []
    worker_url = os.environ.get("WORKER_URL")
    admin_token = os.environ.get("ADMIN_TOKEN")
    if worker_url and admin_token:
        try:
            req = urllib.request.Request(
                f"{worker_url}/admin/export",
                headers={"Authorization": f"Bearer {admin_token}", "User-Agent": "deutschland-daily-mailer/1.0"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read().decode("utf-8").strip()
                if data:
                    recipients = [r.strip() for r in data.split(",") if r.strip()]
            print(f"  📋 Cloudflare購読者: {len(recipients)}件")
        except Exception as e:
            print(f"  ⚠️ Cloudflare取得失敗: {e}")

    # 購読者がいない／取得できないときは MAIL_RECIPIENTS（未設定なら自分宛て）
    if not recipients:
        env = os.environ.get("MAIL_RECIPIENTS", gmail_address)
        recipients = [r.strip() for r in env.split(",") if r.strip()]

    print(f"📧 メール配信中 → {len(recipients)}件（1件ずつ個別送信）")
    text_body = f"{MAG_NAME} {date_str}\n\n最新号はこちら:\n{SITE_URL}"

    sent = 0
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(gmail_address, gmail_password)
            for rcpt in recipients:
                msg = MIMEMultipart("alternative")
                msg["Subject"] = f"🇩🇪 {MAG_NAME} {date_str} — ドイツの今を6本"
                msg["From"] = f"{MAG_NAME} <{gmail_address}>"
                msg["To"] = rcpt
                msg.attach(MIMEText(text_body, "plain", "utf-8"))
                msg.attach(MIMEText(html, "html", "utf-8"))
                try:
                    server.sendmail(gmail_address, [rcpt], msg.as_string())
                    sent += 1
                except Exception as e:
                    print(f"  ⚠️ 送信失敗（1件）: {e}")
        print(f"  ✅ メール送信完了 ({sent}/{len(recipients)}件)")
    except Exception as e:
        print(f"  ❌ メール送信エラー（SMTP接続）: {e}")
    return sent, len(recipients)


if __name__ == "__main__":
    if "--mail-only" in sys.argv:
        send_today_mail_from_docs()
    else:
        print(__doc__)
