import json
import logging
import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import requests

from config import settings

logger = logging.getLogger(__name__)

_COOLDOWN_FILE = Path(__file__).resolve().parent / ".alert_cooldown.json"


class AlertCooldown:
    """In-memory cooldown persisted to disk so it survives process restarts."""

    def __init__(self, default_seconds: float | None = None):
        self.default_seconds = default_seconds or (settings.cooldown_hours * 3600)
        self._last_sent: dict[str, float] = self._load()

    def _load(self) -> dict[str, float]:
        if _COOLDOWN_FILE.exists():
            try:
                return json.loads(_COOLDOWN_FILE.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _persist(self) -> None:
        try:
            _COOLDOWN_FILE.write_text(json.dumps(self._last_sent), encoding="utf-8")
        except OSError as e:
            logger.warning("Could not persist cooldown: %s", e)

    def can_send(self, key: str, cooldown_seconds: float | None = None) -> bool:
        now = time.time()
        last = self._last_sent.get(key, 0)
        if now - last > (cooldown_seconds or self.default_seconds):
            self._last_sent[key] = now
            self._persist()
            return True
        return False

    def reset(self, key: str | None = None) -> None:
        if key is None:
            self._last_sent.clear()
        else:
            self._last_sent.pop(key, None)
        self._persist()


cooldown = AlertCooldown()


def _build_html_body(
    product_name: str,
    url: str,
    price: float,
    target_price: float,
    image_url: str | None = None,
) -> str:
    savings = max(0.0, target_price - price)
    image_html = (
        f'<img src="{image_url}" alt="{product_name}" '
        f'style="max-width:200px;max-height:200px;border-radius:8px;margin-bottom:16px;" />'
        if image_url
        else ""
    )
    return f"""
    <html>
      <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
        <h2 style="color: #2c7a32;">Price Drop Alert: {product_name}</h2>
        {image_html}
        <p><strong>Current price:</strong> ₹{price:,.2f}</p>
        <p><strong>Your target:</strong> ₹{target_price:,.2f}</p>
        <p style="color: #2c7a32;"><strong>You save:</strong> ₹{savings:,.2f}</p>
        <a href="{url}" style="display:inline-block;padding:12px 20px;background:#2c7a32;color:#fff;text-decoration:none;border-radius:6px;">View Product</a>
      </body>
    </html>
    """


def send_email_alert(
    product_name: str,
    url: str,
    price: float,
    target_price: float,
    image_url: str | None = None,
    alert_type: str = "target",
) -> bool:
    sender = settings.email_sender
    receiver = settings.email_receiver
    password = settings.email_app_password

    if not all([sender, receiver, password]):
        logger.warning("Email settings incomplete; skipping email alert.")
        return False

    cooldown_key = f"email:{alert_type}:{url}"
    if not cooldown.can_send(cooldown_key):
        logger.info("Email alert for %s is on cooldown.", product_name)
        return False

    subject = f"Price Drop Alert: {product_name}"
    text_body = f"{product_name} is now ₹{price:,.2f} (target: ₹{target_price:,.2f})\nCheck here: {url}"
    html_body = _build_html_body(product_name, url, price, target_price, image_url)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = receiver
    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as server:
            server.login(sender, password)
            server.sendmail(sender, receiver, msg.as_string())
        logger.info("Email alert sent for %s", product_name)
        return True
    except Exception as e:
        logger.error("Failed to send email alert: %s", e)
        return False


def send_telegram_alert(
    product_name: str,
    url: str,
    price: float,
    target_price: float,
    alert_type: str = "target",
) -> bool:
    bot_token = settings.telegram_bot_token
    chat_id = settings.telegram_chat_id

    if not bot_token or not chat_id:
        logger.debug("Telegram settings missing; skipping Telegram alert.")
        return False

    cooldown_key = f"telegram:{alert_type}:{url}"
    if not cooldown.can_send(cooldown_key):
        logger.info("Telegram alert for %s is on cooldown.", product_name)
        return False

    text = (
        f"📉 *Price Drop Alert*\n\n*{product_name}*\n"
        f"Current: ₹{price:,.2f}\nTarget: ₹{target_price:,.2f}\n[View Product]({url})"
    )
    api_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}

    try:
        response = requests.post(api_url, json=payload, timeout=15)
        response.raise_for_status()
        logger.info("Telegram alert sent for %s", product_name)
        return True
    except Exception as e:
        logger.error("Failed to send Telegram alert: %s", e)
        return False


def send_webhook_alert(
    product_name: str,
    url: str,
    price: float,
    target_price: float,
    alert_type: str = "target",
) -> bool:
    webhook_url = settings.webhook_url
    if not webhook_url:
        logger.debug("Webhook URL not configured; skipping webhook alert.")
        return False

    cooldown_key = f"webhook:{alert_type}:{url}"
    if not cooldown.can_send(cooldown_key):
        logger.info("Webhook alert for %s is on cooldown.", product_name)
        return False

    payload = {
        "product": product_name,
        "url": url,
        "price": price,
        "target_price": target_price,
        "alert_type": alert_type,
        "timestamp": time.time(),
    }
    try:
        response = requests.post(webhook_url, json=payload, timeout=15)
        response.raise_for_status()
        logger.info("Webhook alert sent for %s", product_name)
        return True
    except Exception as e:
        logger.error("Failed to send webhook alert: %s", e)
        return False


def send_desktop_notification(
    product_name: str,
    url: str,
    price: float,
    target_price: float,
) -> bool:
    try:
        from plyer import notification
    except ImportError:
        logger.debug("plyer not installed; skipping desktop notification.")
        return False

    try:
        notification.notify(
            title=f"Price Drop: {product_name}",
            message=f"Now ₹{price:,.2f} (target ₹{target_price:,.2f})",
            app_name="Price Tracker",
            timeout=10,
        )
        logger.info("Desktop notification sent for %s", product_name)
        return True
    except Exception as e:
        logger.error("Failed to send desktop notification: %s", e)
        return False


def send_alert(
    product_name: str,
    url: str,
    price: float,
    target_price: float,
    image_url: str | None = None,
    alert_type: str = "target",
) -> dict[str, bool]:
    """Send alert across all configured channels (filtered by settings.channels)."""
    enabled = set(settings.channels)
    results: dict[str, bool] = {}
    if "email" in enabled:
        results["email"] = send_email_alert(product_name, url, price, target_price, image_url, alert_type)
    if "telegram" in enabled:
        results["telegram"] = send_telegram_alert(product_name, url, price, target_price, alert_type)
    if "webhook" in enabled:
        results["webhook"] = send_webhook_alert(product_name, url, price, target_price, alert_type)
    if "desktop" in enabled:
        results["desktop"] = send_desktop_notification(product_name, url, price, target_price)
    return results
