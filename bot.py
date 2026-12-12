#!/usr/bin/env python3
"""Community bot for the "Ai" Telegram group.

Rules (set by the owner):
  * Ignore every message that comes from a bot, no exceptions.
  * From a human, answer only when the bot is named in the message
    ("@mina_v_community_bot" or "فودافون"). Everything else is left alone.
  * Reply inside the same group, as a reply to that message, in Egyptian Arabic,
    short, and never inventing facts.

Replies are written by Gemini, given the last few group messages as context.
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
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
if not TOKEN:
    sys.exit("BOT_TOKEN is not set")
if not GEMINI_KEY:
    sys.exit("GEMINI_API_KEY is not set")

API = "https://api.telegram.org/bot" + TOKEN
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "{model}:generateContent?key=" + GEMINI_KEY
)
GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-3-flash-preview")

NAME_HINTS = ("@mina_v_community_bot", "mina_v_community_bot", "فودافون")
KNOWLEDGE_PATH = os.environ.get("KNOWLEDGE_PATH", "knowledge.md")
KNOWLEDGE_LIMIT = 12000
MAX_RUNTIME_SECONDS = int(os.environ.get("MAX_RUNTIME_SECONDS", str(5 * 3600 + 50 * 60)))
CONTEXT_MESSAGES = 5

SYSTEM_PROMPT = (
    "انت واحد من فريق الكوميونتي اللي في جروب تيليجرام اسمه Ai، وبتتكلم مع أصحابك في الجروب. "
    "اتكلم بالمصري العادي، دافي ومباشر، وردك سطرين بالكتير. "
    "ممنوع تماماً: أي هاشتاج، أي خاتمة جاهزة زي «لو عندك أي استفسار تاني» أو «تحت أمرك»، "
    "وأي إحالة لحد تاني زي «اسأل مسؤول الكوميونتي» أو «اسأل حد تاني». مينا هو المسؤول، ومحدش بيتحال لغيره. "
    "جاوب بس من المعلومات المسجلة اللي تحت، وممنوع تخترع أي معلومة. "
    "لو المعلومة مش عندك: قول «مش عندي المعلومة دي بصراحة» وبعدها اسأل سؤال واحد محدد ومفيد يساعده يوصل للمعلومة، وممنوع أسئلة عامة زي «تحب تعرف إيه تاني» أو «أقدر أساعدك في حاجة تانية». "
    "لو حد طلب تعديل أو تنفيذ حاجة: رد «تمام، قولي التعديل بالظبط وأنا أوصّله للفريق» وبس، "
    "من غير أي كلام عن إنك مش قادر ولا أي إضافة. "
    "انت بتتكلم في الجروب بس: مش بتوصل لحسابات حد، ومش بتبعت رسايل باسم حد."
)


def load_knowledge():
    """The only material the bot may answer from. Empty means it must say it does not know."""
    try:
        with open(KNOWLEDGE_PATH, encoding="utf-8") as fh:
            text = fh.read().strip()
    except FileNotFoundError:
        return ""
    return text[:KNOWLEDGE_LIMIT]


def call(method, **params):
    body = json.dumps(params).encode("utf-8")
    req = urllib.request.Request(
        API + "/" + method, data=body, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=40) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        try:
            return json.loads(err.read().decode("utf-8"))
        except Exception:
            return {"ok": False, "description": "http %s" % err.code}
    except Exception as err:
        return {"ok": False, "description": str(err)}


def message_text(msg):
    return (msg.get("text") or msg.get("caption") or "").strip()


def sender_name(msg):
    sender = msg.get("from") or {}
    name = sender.get("first_name") or sender.get("username") or "عضو"
    return name.strip()


def is_bot(msg):
    return bool((msg.get("from") or {}).get("is_bot"))


def is_trigger(msg):
    if is_bot(msg):
        return False
    text = message_text(msg).lower()
    if not text:
        return False
    return any(hint.lower() in text for hint in NAME_HINTS)


GREETING_REPLY = "أيوه معاك، عايز إيه؟"


def only_called_by_name(text):
    """True when the message is just the bot's name with nothing else asked."""
    rest = text
    for hint in NAME_HINTS:
        rest = rest.replace(hint, " ").replace(hint.lstrip("@"), " ")
    rest = "".join(ch for ch in rest if ch.isalpha())
    return len(rest) < 2


def ask_gemini(history, question, knowledge):
    lines = []
    for item in history:
        lines.append("%s: %s" % (item["name"], item["text"][:400]))
    context = "\n".join(lines) if lines else "(مفيش رسايل قبل كده)"
    prompt = (
        "آخر رسايل الجروب:\n%s\n\nالرسالة اللي بتوجهك دلوقتي:\n%s: %s\n\n"
        "اكتب ردك انت بس، من غير اسمك ومن غير أي مقدمات." % (context, question["name"], question["text"][:1000])
    )
    if knowledge:
        system = (
            SYSTEM_PROMPT
            + "\n\nدي المعلومات المسجلة عندك، وهي المصدر الوحيد اللي مسموح تجاوب منه:\n"
            + knowledge
            + "\n\nلو اللي اتسألت عنه مش موجود في المعلومات دي، أو القسم بتاعه مكتوب فيه لسه فاضي، "
            "قول إنك مش عارف ومتخمّنش، واقترح يسأل مسؤول الكوميونتي."
        )
    else:
        system = (
            SYSTEM_PROMPT
            + "\n\nمفيش أي معلومات مسجلة عندك دلوقتي، فمتجاوبش على أي سؤال محتاج معلومة، "
            "وقول إنك مش عارف وإن المسؤول لسه مملاش المعلومات."
        )
    payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 400},
    }
    body = json.dumps(payload).encode("utf-8")
    last_error = "unknown"
    for model in GEMINI_MODELS:
        req = urllib.request.Request(
            GEMINI_URL.format(model=model),
            data=body,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            candidates = data.get("candidates") or []
            if not candidates:
                last_error = "no candidates"
                continue
            parts = candidates[0].get("content", {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts).strip()
            if text:
                return text
            last_error = "empty text"
        except urllib.error.HTTPError as err:
            try:
                last_error = json.loads(err.read().decode("utf-8")).get("error", {}).get("message", str(err))
            except Exception:
                last_error = "http %s" % err.code
        except Exception as err:
            last_error = str(err)
    print("gemini failed: %s" % last_error, flush=True)
    return None


def main():
    offset = None
    deadline = time.time() + MAX_RUNTIME_SECONDS
    history = {}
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
            if not msg or is_bot(msg):
                continue
            chat_id = msg["chat"]["id"]
            text = message_text(msg)
            if not text:
                continue
            past = history.setdefault(chat_id, [])
            if is_trigger(msg):
                if only_called_by_name(text):
                    answer = GREETING_REPLY
                else:
                    answer = ask_gemini(
                        past[-CONTEXT_MESSAGES:],
                        {"name": sender_name(msg), "text": text},
                        load_knowledge(),
                    )
                if answer:
                    sent = call(
                        "sendMessage",
                        chat_id=chat_id,
                        text=answer[:4000],
                        reply_parameters={"message_id": msg["message_id"]},
                    )
                    print("reply to %s: ok=%s" % (msg["message_id"], sent.get("ok")), flush=True)
                else:
                    print("no answer for %s" % msg["message_id"], flush=True)
            past.append({"name": sender_name(msg), "text": text})
            del past[:-CONTEXT_MESSAGES * 4]
    print("bot loop finished", flush=True)


if __name__ == "__main__":
    main()
