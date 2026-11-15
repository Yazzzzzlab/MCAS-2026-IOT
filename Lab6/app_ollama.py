import os
import uuid
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
import ollama


# =========================
# Environment Variables
# =========================

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
OLLAMA_MODEL = os.getenv(
    "OLLAMA_MODEL",
    "qwen3:0.6b",
)

if not SECRET_KEY or SECRET_KEY == "CHANGE_ME":
    raise RuntimeError(
        "請在 .env 設定安全的 SECRET_KEY。"
    )


# =========================
# Flask
# =========================

app = Flask(__name__)
app.secret_key = SECRET_KEY


# Lab 用簡化帳號
# 正式系統不應以明文保存密碼
USERS = {
    "admin": "1234",
}


# =========================
# Ollama (Pi 本機模型)
# =========================

ollama_client = ollama.Client(
    host="http://localhost:11434"
)

SYSTEM_PROMPT = (
    "你是友善的助理，"
    "請一律使用繁體中文回答，"
    "回答盡量簡短。"
)

# Ollama 不會幫我們記住對話
# 由 Flask 自己保存：{chat_id: [訊息, ...]}
CHAT_HISTORY = {}

# 只保留最近幾則，避免越聊越慢
MAX_HISTORY = 10


def ask_ollama(
    chat_id,
    message,
):
    history = CHAT_HISTORY.setdefault(
        chat_id,
        [],
    )

    history.append({
        "role": "user",
        "content": message,
    })

    del history[:-MAX_HISTORY]

    response = ollama_client.chat(
        model=OLLAMA_MODEL,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
        ] + history,
        # qwen3 預設會先思考，Pi 上太慢
        think=False,
    )

    reply = (
        response.message.content or ""
    ).strip()

    if not reply:
        reply = "模型沒有回傳文字內容。"

    history.append({
        "role": "assistant",
        "content": reply,
    })

    return reply


# =========================
# Login Required
# =========================

def login_required(view):

    @wraps(view)
    def wrapped(*args, **kwargs):

        if "user" not in session:

            # API 不做 redirect
            if request.path.startswith("/api/"):
                return jsonify({
                    "error": "請先登入"
                }), 401

            return redirect(
                url_for("login")
            )

        return view(*args, **kwargs)

    return wrapped


# =========================
# Login
# =========================

@app.route(
    "/",
    methods=["GET", "POST"],
)
def login():

    if request.method == "POST":

        username = (
            request.form
            .get("username", "")
            .strip()
        )

        password = request.form.get(
            "password",
            "",
        )

        if (
            username in USERS
            and USERS[username] == password
        ):

            session.clear()

            session["user"] = username

            return redirect(
                url_for("chat_room")
            )

        return render_template(
            "login.html",
            msg="帳號或密碼錯誤",
        )

    if "user" in session:
        return redirect(
            url_for("chat_room")
        )

    return render_template(
        "login.html"
    )


# =========================
# Chat Page
# =========================

@app.get("/chat")
@login_required
def chat_room():

    return render_template(
        "chat.html",
        username=session["user"],
        bot_name=OLLAMA_MODEL,
    )


# =========================
# Gemini API
# =========================

@app.post("/api/chat")
@login_required
def api_chat():

    data = (
        request.get_json(
            silent=True
        )
        or {}
    )

    message = str(
        data.get("message", "")
    ).strip()

    if not message:
        return jsonify({
            "error": "訊息不可為空"
        }), 400

    if len(message) > 2000:
        return jsonify({
            "error": "訊息過長"
        }), 400

    try:

        # 每個登入的瀏覽器一個對話編號
        if "chat_id" not in session:
            session["chat_id"] = (
                uuid.uuid4().hex
            )

        reply = ask_ollama(
            session["chat_id"],
            message,
        )

        return jsonify({
            "reply": reply
        })

    except Exception as error:

        print(
            "[Ollama Error]",
            error,
        )

        return jsonify({
            "error":
            "本機模型呼叫失敗，"
            "請確認 Ollama 有在執行。"
        }), 502


# =========================
# Reset Conversation
# =========================

@app.post("/api/reset")
@login_required
def reset_chat():

    CHAT_HISTORY.pop(
        session.get("chat_id"),
        None,
    )

    return jsonify({
        "ok": True
    })


# =========================
# Logout
# =========================

@app.post("/logout")
@login_required
def logout():

    session.clear()

    return redirect(
        url_for("login")
    )


# =========================
# Run Server
# =========================

if __name__ == "__main__":

    print(
        "=== Lab6 Flask Server ==="
    )

    print(
        "Listening on "
        "http://0.0.0.0:3000"
    )

    print(
        "Debug mode is OFF"
    )

    app.run(
        host="0.0.0.0",
        port=3000,
        debug=False,
    )
