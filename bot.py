#!/usr/bin/env python3
"""Community bot for the "Ai" Telegram group.

Rules (set by the owner):
  * Ignore every message that comes from a bot, no exceptions.
  * From a human, answer only when the bot is named in the message
    ("@mina_v_community_bot" or "فودافون"). Everything else is left alone.
  * Reply inside the same group, as a reply to that message.

Runs as a long-polling loop; GitHub Actions starts it every few hours.
Only the Python standard library is used.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not TOKEN:
    sys.exit("BOT_TOKEN is not set")

API = "https://api.telegram.org/bot" + TOKEN
NAME_HINTS = ("@mina_v_community_bot", "mina_v_community_bot", "فودافون")
MAX_RUNTIME_SECONDS = int(os.environ.get("MAX_RUNTIME_SECONDS", str(5 * 3600 + 50 * 60)))
REPLY_TEXT = os.environ.get("REPLY_TEXT", "أيوه، أنا هنا ✅")


def call(method, **params):
    body = json.dumps(params).encode("utf-8")
    req = urllib.request.Request(
        API + "/" + method,
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=40) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        try:
            return json.loads(err.read().decode("utf-8"))
        except Exception:
            return {"ok": False, "description": "http %s" % err.code}
    except Exception as err:  # network hiccup
        return {"ok": False, "description": str(err)}


def message_text(msg):
    return msg.get("text") or msg.get("caption") or ""


def should_answer(msg):
    sender = msg.get("from") or {}
    if sender.get("is_bot"):
        return False
    text = message_text(msg).lower()
    if not text:
        return False
    return any(hint.lower() in text for hint in NAME_HINTS)


def main():
    offset = None
    deadline = time.time() + MAX_RUNTIME_SECONDS
    print("bot loop started, runtime cap %ss" % MAX_RUNTIME_SECONDS, flush=True)
    while time.time() < deadline:
        params = {"timeout": 25, "limit": 50}
        if offset is not None:
            params["offset"] = offset
        data = call("getUpdates", **params)
        if not data.get("ok"):
            print("getUpdates failed: %s" % data.get("description"), flush=True)
            time.sleep(5)
            continue
        for update in data.get("result", []):
            offset = update["update_id"] + 1
            msg = update.get("message") or update.get("channel_post")
            if not msg or not should_answer(msg):
                continue
            sent = call(
                "sendMessage",
                chat_id=msg["chat"]["id"],
                text=REPLY_TEXT,
                reply_parameters={"message_id": msg["message_id"]},
            )
            print(
                "reply to %s in %s: ok=%s"
                % (msg["message_id"], msg["chat"]["id"], sent.get("ok")),
                flush=True,
            )
    print("bot loop finished", flush=True)


if __name__ == "__main__":
    main()
