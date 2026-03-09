#!/usr/bin/env python3
import sys
import json
import re
from bson import ObjectId
from llama_cpp import Llama
from pymongo import MongoClient
from pymongo.server_api import ServerApi

MODEL_PATH = r"F:\Intern Project\SmartElevator\Model\Elevator_Assistant.Q4_K_M.gguf"

MONGO_URI = "mongodb+srv://SmartElevator:SmartElevator@smartelevatormanagement.clbn8hz.mongodb.net/?appName=SmartElevatorManagement"
DATABASE_NAME = "ElevatorManagement"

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

COLLECTIONS = {
    "Alert": "Alert",
    "Behavior": "Behavior",
    "Elevator": "Elevator",
    "Personnel": "Personnel",
    "Strange_objects": "Strange_objects",
}


def connect_mongodb():
    client = MongoClient(MONGO_URI, server_api=ServerApi("1"))
    client.admin.command("ping")
    db = client[DATABASE_NAME]
    return client, db


def serialize_doc(doc):
    out = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            out[k] = str(v)
        else:
            out[k] = v
    return out


def get_collection(db, name):
    return db[name]


def fetch_documents(db, collection_name, query=None, limit=20):
    query = query or {}
    docs = list(get_collection(db, collection_name).find(query).limit(limit))
    return [serialize_doc(doc) for doc in docs]


def build_context(db, user_question, limit_per_collection=10):
    context = {}
    q = user_question.lower()

    employee_ids = re.findall(r"\bEMP\d+\b", user_question, flags=re.IGNORECASE)
    elevator_ids = re.findall(r"\bELV\d+\b", user_question, flags=re.IGNORECASE)

    employee_id = employee_ids[0].upper() if employee_ids else None
    elevator_id = elevator_ids[0].upper() if elevator_ids else None

    if employee_id:
        context["Personnel"] = fetch_documents(
            db,
            COLLECTIONS["Personnel"],
            {"employee_id": employee_id},
            limit_per_collection
        )
        context["Behavior"] = fetch_documents(
            db,
            COLLECTIONS["Behavior"],
            {"employee_id": employee_id},
            limit_per_collection
        )
        context["Alert"] = fetch_documents(
            db,
            COLLECTIONS["Alert"],
            {"employee_id": employee_id},
            limit_per_collection
        )

    if elevator_id:
        context["Elevator"] = fetch_documents(
            db,
            COLLECTIONS["Elevator"],
            {"elevator_id": elevator_id},
            limit_per_collection
        )
        context["Behavior"] = context.get("Behavior", []) + fetch_documents(
            db,
            COLLECTIONS["Behavior"],
            {"elevator_id": elevator_id},
            limit_per_collection
        )
        context["Alert"] = context.get("Alert", []) + fetch_documents(
            db,
            COLLECTIONS["Alert"],
            {"elevator_id": elevator_id},
            limit_per_collection
        )
        context["Strange_objects"] = fetch_documents(
            db,
            COLLECTIONS["Strange_objects"],
            {"elevator_id": elevator_id},
            limit_per_collection
        )

    if not employee_id and not elevator_id:
        if any(word in q for word in ["cảnh báo", "alert", "warning", "bất thường", "sự cố"]):
            context["Alert"] = fetch_documents(db, COLLECTIONS["Alert"], {}, limit_per_collection)
            context["Behavior"] = fetch_documents(db, COLLECTIONS["Behavior"], {}, limit_per_collection)
        elif any(word in q for word in ["nhân sự", "nhan su", "employee", "nhân viên"]):
            context["Personnel"] = fetch_documents(db, COLLECTIONS["Personnel"], {}, limit_per_collection)
        elif any(word in q for word in ["thang máy", "thang may", "elevator", "tầng", "door", "people count"]):
            context["Elevator"] = fetch_documents(db, COLLECTIONS["Elevator"], {}, limit_per_collection)
        else:
            context["Alert"] = fetch_documents(db, COLLECTIONS["Alert"], {}, 5)
            context["Behavior"] = fetch_documents(db, COLLECTIONS["Behavior"], {}, 5)
            context["Elevator"] = fetch_documents(db, COLLECTIONS["Elevator"], {}, 5)
            context["Personnel"] = fetch_documents(db, COLLECTIONS["Personnel"], {}, 5)
            context["Strange_objects"] = fetch_documents(db, COLLECTIONS["Strange_objects"], {}, 5)

    for key in list(context.keys()):
        seen = set()
        deduped = []
        for item in context[key]:
            marker = item.get("_id", json.dumps(item, ensure_ascii=False, sort_keys=True))
            if marker not in seen:
                seen.add(marker)
                deduped.append(item)
        context[key] = deduped

    return context


def print_context_json(context):
    context_json = json.dumps(context, ensure_ascii=False, indent=2)
    print("\n===== CONTEXT_JSON FROM MONGODB =====")
    print(context_json)
    print("===== END CONTEXT_JSON =====\n")
    return context_json


def build_messages(user_question, context_json):
    user_content = f"""Câu hỏi người dùng:
{user_question}

CONTEXT_JSON:
{context_json}

Hãy trả lời người dùng chỉ dựa trên CONTEXT_JSON ở trên.
"""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content}
    ]


def create_llm():
    return Llama(
        model_path=MODEL_PATH,
        n_ctx=4096,
        n_threads=0,
        n_gpu_layers=0,
        verbose=False,
    )


def answer_with_context(llm, user_question, context_json):
    messages = build_messages(user_question, context_json)

    resp_iter = llm.create_chat_completion(
        messages=messages,
        temperature=0.2,
        top_p=0.9,
        max_tokens=512,
        stream=True,
    )

    sys.stdout.write("Trợ lý: ")
    sys.stdout.flush()

    chunks = []
    try:
        for chunk in resp_iter:
            delta = chunk["choices"][0].get("delta", {}).get("content", "")
            if delta:
                chunks.append(delta)
                sys.stdout.write(delta)
                sys.stdout.flush()
    except KeyboardInterrupt:
        sys.stdout.write("\n(đã dừng)\n")
        sys.stdout.flush()

    print("\n")
    return "".join(chunks).strip()


def chatbot():
    try:
        mongo_client, db = connect_mongodb()
        print("Đã kết nối MongoDB thành công.")
        print("Database:", DATABASE_NAME)
        print("Collections:", db.list_collection_names())
    except Exception as e:
        print(f"Lỗi kết nối MongoDB: {e}")
        return

    try:
        llm = create_llm()
    except Exception as e:
        print(f"Lỗi khởi tạo model: {e}")
        return

    print("\nChatbot đã sẵn sàng.")
    print("Gõ /exit để thoát")
    print("Gõ /collections để xem danh sách collection")
    print("Gõ /show all để in thử dữ liệu mẫu\n")

    while True:
        try:
            user = input("Bạn: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nTạm biệt!")
            break

        if not user:
            continue

        if user.lower() in ["/exit", "exit", "quit", "/quit"]:
            print("Tạm biệt!")
            break

        if user.lower() == "/collections":
            print("Collections:", db.list_collection_names(), "\n")
            continue

        if user.lower() == "/show all":
            preview = {}
            for name in db.list_collection_names():
                preview[name] = fetch_documents(db, name, {}, 3)
            print_context_json(preview)
            continue

        try:
            context = build_context(db, user, limit_per_collection=10)
            context_json = print_context_json(context)
            answer_with_context(llm, user, context_json)
        except Exception as e:
            print(f"Lỗi xử lý câu hỏi: {e}\n")

    mongo_client.close()


if __name__ == "__main__":
    chatbot()