import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import notifier as notifier_mod


def test_webhook_sent(monkeypatch):
    monkeypatch.setenv("WEBHOOK_URL", "https://example.com/hook")
    monkeypatch.setenv("CHANNELS", "webhook")
    notifier_mod.cooldown.reset()
    with mock.patch("notifier.requests.post") as post:
        post.return_value = mock.Mock(raise_for_status=lambda: None)
        res = notifier_mod.send_webhook_alert("X", "https://x", 10, 20)
        assert res is True
        post.assert_called_once()
        body = post.call_args.kwargs["json"]
        assert body["product"] == "X" and body["price"] == 10


def test_webhook_skipped_without_url(monkeypatch):
    monkeypatch.setenv("WEBHOOK_URL", "")
    monkeypatch.setenv("CHANNELS", "webhook")
    assert notifier_mod.send_webhook_alert("X", "https://x", 10, 20) is False


def test_cooldown_persists(tmp_path, monkeypatch):
    monkeypatch.setattr(notifier_mod, "_COOLDOWN_FILE", tmp_path / "cd.json")
    monkeypatch.setenv("COOLDOWN_HOURS", "1")
    cd = notifier_mod.AlertCooldown()
    assert cd.can_send("k") is True
    assert cd.can_send("k") is False
    # A fresh instance should load the persisted state.
    cd2 = notifier_mod.AlertCooldown()
    assert cd2.can_send("k") is False
