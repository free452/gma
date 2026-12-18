
import smtplib
import ssl
import streamlit as st

from email.message import EmailMessage
from datetime import datetime, timezone


def send_security_notifications(
    target_email: str,
    reason: str,
    restriction_status: str,
    source_ip: str = "取得できませんでした"
):
    """
    GMA Shield security notifications.
    Sends separate emails to admin and target user.
    """

    try:
        config = st.secrets["gma_mail"]
        sender = config["sender"]
        password = config["app_password"]
        admin_email = config["admin_email"]
    except Exception as exc:
        st.session_state["gma_mail_last_error"] = "メール設定エラー: " + type(exc).__name__
        return False

    detected_at = datetime.now(
        timezone.utc
    ).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

    # 管理者向け通知
    admin_msg = EmailMessage()
    admin_msg["Subject"] = "[GMA Shield] セキュリティ警告"
    admin_msg["From"] = sender
    admin_msg["To"] = admin_email

    admin_msg.set_content(f"""
GMA Shield セキュリティ通知

検知日時: {detected_at}
対象アカウント: {target_email}
検知理由: {reason}
接続元IP: {source_ip}
一時制限状況: {restriction_status}

GMA Shieldからの自動通知です。
""")

    # 対象ユーザー向け通知
    user_msg = EmailMessage()
    user_msg["Subject"] = "[GMA] セキュリティに関するお知らせ"
    user_msg["From"] = sender
    user_msg["To"] = target_email

    user_msg.set_content(f"""
GMAをご利用いただきありがとうございます。

お客様のアカウントで、
通常と異なるアクセスが検知されました。

検知日時: {detected_at}
検知内容: {reason}
アカウントの制限状況: {restriction_status}

ご自身の操作でない場合は、
GMAの公式サイトからアカウントの状態を確認してください。

メールへの返信でパスワードや認証コードを
送信しないでください。

GMA Shield Security Team
""")

    # Gmail SMTPで送信
    context = ssl.create_default_context()

    try:
        with smtplib.SMTP_SSL(
            "smtp.gmail.com",
            465,
            context=context,
            timeout=20
        ) as server:

            server.login(sender, password)

            server.send_message(admin_msg)
            server.send_message(user_msg)

        st.session_state["gma_mail_last_error"] = ""
        return True

    except Exception as exc:
        # 認証情報やメール本文を表示せず、エラー種別だけを記録
        st.session_state["gma_mail_last_error"] = "SMTP送信エラー: " + type(exc).__name__
        return False
