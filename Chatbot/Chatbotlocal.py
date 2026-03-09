from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import os
from typing import Dict, List, Optional
from llama_cpp import Llama

# =========================
# CONFIG
# =========================
MODEL_PATH = r"F:\Intern Project\SmartElevator\Model\Elevator_Assistant.Q4_K_M.gguf"

# UI của bạn ở đây (đúng theo bạn gửi)
UI_DIR = r"F:\Intern Project\SmartElevator\UX_UI"

SYSTEM_PROMPT = """Bạn là Chuyên viên quản lý và giám sát thang máy cho hệ thống SmartElevator Management.

Dữ liệu từ các collection MongoDB:
1. Personnel: Nhân sự, thời gian nhận diện
2. Behavior: Hành vi, tư thế, alerts
3. Elevator: Trạng thái thang máy, số người
4. Strange_objects: Vật thể lạ phát hiện
5. Alerts: Lịch sử cảnh báo

QUY TẮC:
- Chỉ phân tích dựa trên dữ liệu từ database
- Không bịa số liệu
- Không trả lời các câu hỏi ngoài dữ liệu và hệ thống
- Ưu tiên danh sách cảnh báo
- Đưa ra khuyến nghị an toàn
- tìm kiếm mối liên hệ giữa nhân sự, hành vi và trạng thái thang máy
- giám sát vật thể lạ để cảnh báo nguy hiểm

Trả về JSON khi yêu cầu báo cáo, ngôn ngữ tự nhiên cho câu hỏi.
"""

# conversations[session_id] = [{"role":"system"|"user"|"assistant","content":"..."}]
conversations: Dict[str, List[Dict[str, str]]] = {}

# LLM singleton (Python <3.10 compatible)
LLM: Optional[Llama] = None

# =========================
# APP INIT
# =========================
# static_url_path="" để /styles.css, /script.js load từ root
app = Flask(__name__, static_folder=UI_DIR, static_url_path="")
CORS(app)


def init_llm() -> None:
    global LLM
    if LLM is not None:
        return

    if not os.path.exists(MODEL_PATH):
        raise FileNotFoundError(f"MODEL_PATH không tồn tại: {MODEL_PATH}")

    LLM = Llama(
        model_path=MODEL_PATH,
        n_ctx=int(os.environ.get("LLM_N_CTX", "4096")),
        n_threads=int(os.environ.get("LLM_N_THREADS", "0")),
        n_gpu_layers=int(os.environ.get("LLM_N_GPU_LAYERS", "0")),
        verbose=False,
    )


def generate_reply(messages: List[Dict[str, str]]) -> str:
    init_llm()
    assert LLM is not None

    temperature = float(os.environ.get("LLM_TEMPERATURE", "0.7"))
    top_p = float(os.environ.get("LLM_TOP_P", "0.9"))
    max_tokens = int(os.environ.get("LLM_MAX_TOKENS", "512"))

    resp = LLM.create_chat_completion(
        messages=messages,
        temperature=temperature,
        top_p=top_p,
        max_tokens=max_tokens,
        stream=False,
    )
    return (resp["choices"][0]["message"]["content"] or "").strip()


# =========================
# UI ROUTES
# =========================
@app.route("/")
def index():
    # serve UI
    return send_from_directory(UI_DIR, "index.html")


@app.route("/<path:path>")
def static_files(path: str):
    # serve styles.css, script.js, images, v.v.
    return send_from_directory(UI_DIR, path)


# =========================
# API ROUTES
# =========================
@app.route("/api/chat", methods=["POST"])
def chat():
    try:
        data = request.json or {}
        user_message = (data.get("message") or "").strip()
        session_id = (data.get("session_id") or "default").strip()

        if not user_message:
            return jsonify({"success": False, "error": "message rỗng"}), 400

        # init session
        if session_id not in conversations or len(conversations[session_id]) == 0:
            conversations[session_id] = [{"role": "system", "content": SYSTEM_PROMPT}]

        # add user message
        conversations[session_id].append({"role": "user", "content": user_message})

        # generate assistant reply
        assistant_message = generate_reply(conversations[session_id])
        if not assistant_message:
            assistant_message = "(không có phản hồi từ model)"

        # add assistant response
        conversations[session_id].append({"role": "assistant", "content": assistant_message})

        # limit history size (giữ system + N tin nhắn gần nhất)
        max_messages = int(os.environ.get("MAX_HISTORY_MESSAGES", "41"))  # 1 system + 40
        if len(conversations[session_id]) > max_messages:
            system_msg = conversations[session_id][0]
            tail = conversations[session_id][-(max_messages - 1):]
            conversations[session_id] = [system_msg] + tail

        return jsonify({"success": True, "message": assistant_message})

    except Exception as e:
        return jsonify({"success": False, "error": f"Lỗi: {str(e)}"}), 500


@app.route("/api/clear", methods=["POST"])
def clear_history():
    data = request.json or {}
    session_id = (data.get("session_id") or "default").strip()
    conversations[session_id] = []
    return jsonify({"success": True})


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "success": True,
        "model_exists": os.path.exists(MODEL_PATH),
        "ui_exists": os.path.exists(os.path.join(UI_DIR, "index.html")),
        "ui_dir": UI_DIR,
        "model_path": MODEL_PATH,
        "python_version": os.sys.version,
    })


# =========================
# OPTIONAL: TERMINAL CHAT (giữ full chức năng debug)
# =========================
def run_terminal_chat():
    init_llm()
    history: List[Dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    print("Chatbot terminal đã sẵn sàng. Gõ /exit để thoát, /reset để xóa hội thoại.\n")

    while True:
        try:
            user = input("Bạn: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nTạm biệt!")
            return

        if not user:
            continue
        if user.lower() in ["/exit", "exit", "quit", "/quit"]:
            print("Tạm biệt!")
            return
        if user.lower() == "/reset":
            history = [{"role": "system", "content": SYSTEM_PROMPT}]
            print("Đã reset hội thoại.\n")
            continue

        history.append({"role": "user", "content": user})
        answer = generate_reply(history)
        history.append({"role": "assistant", "content": answer})
        print(f"Trợ lý: {answer}\n")


# =========================
# MAIN
# =========================
if __name__ == "__main__":
    print("AI Chatbot SmartElevator đang chạy...")
    print("Truy cập: http://localhost:5432")
    print("UI_DIR:", UI_DIR)
    print("MODEL_PATH:", MODEL_PATH)
    # Nếu muốn chạy terminal chat thay vì web:
    # run_terminal_chat()

    app.run(host="0.0.0.0", port=5432, debug=True)