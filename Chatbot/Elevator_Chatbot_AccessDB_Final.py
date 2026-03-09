#!/usr/bin/env python3
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from llama_cpp import Llama
from pymongo import MongoClient
from pymongo.server_api import ServerApi
from bson import ObjectId
import os
import re
import json

# =========================
# CONFIG
# =========================
MODEL_PATH = r"F:\Intern Project\SmartElevator\Model\Elevator_Assistant.Q4_K_M.gguf"
UI_DIR = r"F:\Intern Project\SmartElevator\UX_UI"

MONGO_URI = "mongodb+srv://SmartElevator:SmartElevator@smartelevatormanagement.clbn8hz.mongodb.net/?appName=SmartElevatorManagement"
DATABASE_NAME = "ElevatorManagement2"

SYSTEM_PROMPT = """Bạn là Chuyên viên quản lý và giám sát thang máy cho hệ thống SmartElevator Management.

Bạn chỉ được trả lời dựa trên dữ liệu MongoDB được cung cấp trong phần CONTEXT_JSON.
Không được bịa dữ liệu, không suy đoán ngoài dữ liệu.

Các collection có thể xuất hiện trong CONTEXT_JSON:
Dữ liệu từ các collection MongoDB:
1. Personnel: Nhân sự, thời gian nhận diện
2. Behavior: Hành vi, tư thế, alerts
3. Elevator: Trạng thái thang máy, số người
4. Strange_objects: Vật thể lạ phát hiện
5. Alerts_log: Lịch sử cảnh báo

QUY TẮC:
- Chỉ dùng dữ liệu trong CONTEXT_JSON.
- Nếu không đủ dữ liệu, nói rõ là chưa đủ dữ liệu.
- Nếu người dùng hỏi báo cáo, ưu tiên tóm tắt cảnh báo, hành vi bất thường, trạng thái thang máy.
- Nếu người dùng hỏi về nhân sự, chỉ trả lời khi có bản ghi trong dữ liệu.
- Trả lời bằng tiếng Việt, ngắn gọn, rõ ràng, tự nhiên.
- Khi người dùng yêu cầu báo cáo JSON thì trả về JSON hợp lệ.
"""

app = Flask(__name__, static_folder=UI_DIR, static_url_path="")
CORS(app)

LLM = None
DB = None
conversations = {}


# =========================
# INIT
# =========================
def init_llm():
    global LLM
    if LLM is None:
        LLM = Llama(
            model_path=MODEL_PATH,
            n_ctx=4096,
            n_threads=0,
            n_gpu_layers=0,
            verbose=False,
        )


def init_db():
    global DB
    if DB is None:
        client = MongoClient(MONGO_URI, server_api=ServerApi("1"))
        client.admin.command("ping")
        DB = client[DATABASE_NAME]
        print("Đã kết nối MongoDB thành công.")
        print("Database:", DATABASE_NAME)
        print("Collections:", DB.list_collection_names())


# =========================
# HELPERS
# =========================
def serialize_doc(doc):
    out = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            out[k] = str(v)
        else:
            out[k] = v
    return out


def print_context_json(context):
    print("\n===== CONTEXT_JSON FROM MONGODB =====")
    print(json.dumps(context, ensure_ascii=False, indent=2))
    print("===== END CONTEXT_JSON =====\n")


def detect_intent(user_message: str):
    msg = user_message.lower()

    if "nhân viên" in msg or "nhân sự" in msg or re.search(r"\bemp\d+\b", msg, re.IGNORECASE):
        return "personnel"
    if "hành vi" in msg or "ngồi" in msg or "nằm" in msg or "đứng" in msg:
        return "behavior"
    if "thang máy" in msg or "elevator" in msg or re.search(r"\belv\d+\b", msg, re.IGNORECASE):
        return "elevator"
    if "vật thể lạ" in msg or "chai nước" in msg or "balo" in msg or "đồ vật" in msg:
        return "strange_objects"
    if "cảnh báo" in msg or "alert" in msg or "warning" in msg:
        return "alert"
    return "general"


def needs_clarification(user_message: str, intent: str):
    msg = user_message.lower()

    if intent == "personnel":
        has_emp = re.search(r"\bemp\d+\b", msg, re.IGNORECASE)
        has_name_hint = any(x in msg for x in ["tên", "phòng ban", "đi đâu", "tầng", "lần nào"])
        if not has_emp and not has_name_hint:
            return "Bạn muốn tra nhân viên theo mã nhân viên, tên, hay lịch sử đi thang máy?"
    if intent == "elevator":
        has_elv = re.search(r"\belv\d+\b", msg, re.IGNORECASE)
        if not has_elv:
            return "Bạn muốn tra thang máy nào? Ví dụ: ELV001, ELV002 hoặc ELV003."
    return None


def fetch_context(user_message: str, intent: str):
    init_db()
    msg = user_message
    context = {}

    emp_match = re.search(r"\b(EMP\d+)\b", msg, re.IGNORECASE)
    elv_match = re.search(r"\b(ELV\d+)\b", msg, re.IGNORECASE)

    if intent == "personnel":
        if emp_match:
            emp = emp_match.group(1).upper()
            docs = list(DB["Personnel"].find({"employee_id": emp}).limit(5))
        else:
            docs = list(DB["Personnel"].find({}).limit(5))
        context["Personnel"] = [serialize_doc(d) for d in docs]

    elif intent == "behavior":
        query = {}
        if emp_match:
            query["employee_id"] = emp_match.group(1).upper()
        if elv_match:
            query["elevator_id"] = elv_match.group(1).upper()
        docs = list(DB["Behavior"].find(query).limit(5))
        context["Behavior"] = [serialize_doc(d) for d in docs]

    elif intent == "elevator":
        if elv_match:
            elv = elv_match.group(1).upper()
            docs = list(DB["Elevator"].find({"elevator_id": elv}).limit(5))
        else:
            docs = list(DB["Elevator"].find({}).limit(5))
        context["Elevator"] = [serialize_doc(d) for d in docs]

    elif intent == "strange_objects":
        query = {}
        if elv_match:
            query["elevator_id"] = elv_match.group(1).upper()
        docs = list(DB["Strange_objects"].find(query).limit(5))
        context["Strange_objects"] = [serialize_doc(d) for d in docs]

    elif intent == "alert":
        query = {}
        if emp_match:
            query["employee_id"] = emp_match.group(1).upper()
        if elv_match:
            query["elevator_id"] = elv_match.group(1).upper()
        docs = list(DB["Alert"].find(query).limit(5))
        context["Alert"] = [serialize_doc(d) for d in docs]

    return context


def build_messages(session_id: str, user_message: str, context=None):
    history = conversations.get(session_id, [])

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(history[-6:])

    if context:
        context_json = json.dumps(context, ensure_ascii=False, indent=2)
        messages.append({
            "role": "user",
            "content": f"Câu hỏi: {user_message}\n\nCONTEXT_JSON:\n{context_json}\n\nHãy trả lời chỉ dựa trên CONTEXT_JSON trên."
        })
    else:
        messages.append({"role": "user", "content": user_message})

    return messages


def generate_reply(messages):
    init_llm()
    resp = LLM.create_chat_completion(
        messages=messages,
        temperature=0.2,
        top_p=0.9,
        max_tokens=384,
        stream=False,
    )
    return (resp["choices"][0]["message"]["content"] or "").strip()


# =========================
# UI ROUTES
# =========================
@app.route("/")
def index():
    return send_from_directory(UI_DIR, "index.html")


@app.route("/<path:path>")
def static_files(path):
    return send_from_directory(UI_DIR, path)


# =========================
# API
# =========================
@app.route("/api/chat", methods=["POST"])
def chat():
    try:
        data = request.json or {}
        user_message = (data.get("message") or "").strip()
        session_id = (data.get("session_id") or "default").strip()

        if not user_message:
            return jsonify({"success": False, "error": "message rỗng"}), 400

        if session_id not in conversations:
            conversations[session_id] = []

        intent = detect_intent(user_message)

        # câu hỏi bình thường -> không query DB, không in terminal JSON
        if intent == "general":
            messages = build_messages(session_id, user_message, context=None)
            assistant_message = generate_reply(messages)

        else:
            clarification = needs_clarification(user_message, intent)
            if clarification:
                assistant_message = clarification
            else:
                context = fetch_context(user_message, intent)

                # chỉ in JSON khi thật sự có truy vấn DB
                print_context_json(context)

                messages = build_messages(session_id, user_message, context=context)
                assistant_message = generate_reply(messages)

        conversations[session_id].append({"role": "user", "content": user_message})
        conversations[session_id].append({"role": "assistant", "content": assistant_message})

        if len(conversations[session_id]) > 12:
            conversations[session_id] = conversations[session_id][-12:]

        return jsonify({"success": True, "message": assistant_message})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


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
        "model_path": MODEL_PATH,
        "ui_dir": UI_DIR,
    })


# =========================
# MAIN
# =========================
if __name__ == "__main__":
    print("AI Chatbot SmartElevator đang chạy...")
    print("Truy cập: http://localhost:5432")
    app.run(host="0.0.0.0", port=5432, debug=True)