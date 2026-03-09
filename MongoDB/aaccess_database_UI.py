from flask import Flask, request, redirect, url_for, render_template_string
from pymongo import MongoClient
from pymongo.server_api import ServerApi
from bson import ObjectId
import json

app = Flask(__name__)

uri = "mongodb+srv://SmartElevator:SmartElevator@smartelevatormanagement.clbn8hz.mongodb.net/?appName=SmartElevatorManagement"
DATABASE_NAME = "ElevatorManagement2"

client = MongoClient(uri, server_api=ServerApi("1"))
db = client[DATABASE_NAME]

def get_collection(name):
    return db[name]

def get_collection_names():
    return sorted(db.list_collection_names())

def serialize_doc(doc):
    out = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            out[k] = str(v)
        else:
            out[k] = v
    return out

def get_stats():
    stats = {}
    for name in get_collection_names():
        stats[name] = get_collection(name).count_documents({})
    return stats

HTML = """
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <title>SmartElevator MongoDB Manager</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 0; background: #f4f6f9; }
        .container { display: flex; min-height: 100vh; }
        .sidebar { width: 260px; background: #1f2937; color: white; padding: 20px; }
        .sidebar a {
            display: block; color: white; text-decoration: none;
            padding: 10px; margin: 8px 0; border-radius: 8px; background: #374151;
        }
        .sidebar a:hover { background: #4b5563; }
        .main { flex: 1; padding: 24px; }
        .card {
            background: white; border-radius: 12px; padding: 18px; margin-bottom: 20px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
        }
        textarea, input, button {
            width: 100%; padding: 10px; margin-top: 8px; margin-bottom: 12px;
            border-radius: 8px; border: 1px solid #ccc; box-sizing: border-box;
            font-family: monospace;
        }
        button { background: #2563eb; color: white; border: none; cursor: pointer; }
        button:hover { background: #1d4ed8; }
        table { width: 100%; border-collapse: collapse; background: white; }
        th, td {
            border: 1px solid #ddd; padding: 8px; text-align: left; vertical-align: top;
            font-size: 13px;
        }
        th { background: #e5e7eb; }
        pre {
            margin: 0; white-space: pre-wrap; word-wrap: break-word; max-width: 300px;
        }
        .stats {
            display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px;
        }
        .stat-box {
            background: #ffffff; padding: 14px; border-radius: 10px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.06);
        }
        .msg { padding: 12px; border-radius: 8px; margin-bottom: 12px; }
        .ok { background: #dcfce7; color: #166534; }
        .err { background: #fee2e2; color: #991b1b; }
        .muted { color: #666; font-size: 13px; }
    </style>
</head>
<body>
<div class="container">
    <div class="sidebar">
        <h2>SmartElevator</h2>
        <p>Collections</p>
        {% for c in collections %}
            <a href="{{ url_for('view_collection', collection_name=c) }}">{{ c }}</a>
        {% endfor %}
    </div>

    <div class="main">
        <div class="card">
            <h1>SmartElevator MongoDB Manager</h1>
            <p class="muted">Database: {{ database_name }}</p>
        </div>

        <div class="card">
            <h3>Thống kê collection</h3>
            <div class="stats">
                {% for name, count in stats.items() %}
                    <div class="stat-box">
                        <strong>{{ name }}</strong>
                        <div>{{ count }} bản ghi</div>
                    </div>
                {% endfor %}
            </div>
        </div>

        {% if message %}
            <div class="msg {{ 'ok' if ok else 'err' }}">{{ message }}</div>
        {% endif %}

        {% if selected_collection %}
            <div class="card">
                <h2>Collection: {{ selected_collection }}</h2>
                <p class="muted">Số dòng đang hiển thị: {{ results|length }}</p>

                <form method="post">
                    <label>MongoDB Query JSON</label>
                    <textarea name="query" rows="6">{{ query_text }}</textarea>

                    <label>Giới hạn số bản ghi</label>
                    <input type="number" name="limit" value="{{ limit }}" min="1" max="1000">

                    <button type="submit">Chạy truy vấn</button>
                </form>
            </div>

            <div class="card">
                <h3>Dữ liệu</h3>

                {% if results and columns %}
                    <p class="muted">Cột tìm thấy: {{ columns|join(', ') }}</p>
                    <table>
                        <thead>
                            <tr>
                                {% for col in columns %}
                                    <th>{{ col }}</th>
                                {% endfor %}
                            </tr>
                        </thead>
                        <tbody>
                            {% for row in results %}
                                <tr>
                                    {% for col in columns %}
                                        <td><pre>{{ row.get(col, "") }}</pre></td>
                                    {% endfor %}
                                </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                {% else %}
                    <p><strong>Không có dữ liệu.</strong></p>
                    <p class="muted">Hãy kiểm tra lại tên collection hoặc dữ liệu trong MongoDB.</p>
                {% endif %}
            </div>
        {% else %}
            <div class="card">
                <h3>Danh sách collection thực tế từ MongoDB</h3>
                <pre>{{ collections }}</pre>
            </div>
        {% endif %}
    </div>
</div>
</body>
</html>
"""

@app.route("/", methods=["GET"])
def home():
    collections = get_collection_names()
    return render_template_string(
        HTML,
        database_name=DATABASE_NAME,
        collections=collections,
        stats=get_stats(),
        selected_collection=None,
        results=[],
        columns=[],
        query_text="{}",
        limit=50,
        message=None,
        ok=True
    )

@app.route("/collection/<collection_name>", methods=["GET", "POST"])
def view_collection(collection_name):
    collections = get_collection_names()
    if collection_name not in collections:
        return f"Collection '{collection_name}' không tồn tại. Collections hiện có: {collections}", 404

    query_text = "{}"
    limit = 50
    message = None
    ok = True
    results = []

    if request.method == "POST":
        query_text = request.form.get("query", "{}")
        limit = int(request.form.get("limit", 50))

    try:
        query = json.loads(query_text) if query_text.strip() else {}
        docs = list(get_collection(collection_name).find(query).limit(limit))
        results = [serialize_doc(doc) for doc in docs]
        message = f"Đã tải {len(results)} bản ghi từ collection '{collection_name}'"
    except Exception as e:
        message = f"Lỗi query: {e}"
        ok = False
        results = []

    columns = []
    for row in results:
        for key in row.keys():
            if key not in columns:
                columns.append(key)

    return render_template_string(
        HTML,
        database_name=DATABASE_NAME,
        collections=collections,
        stats=get_stats(),
        selected_collection=collection_name,
        results=results,
        columns=columns,
        query_text=query_text,
        limit=limit,
        message=message,
        ok=ok
    )

if __name__ == "__main__":
    client.admin.command("ping")
    print("Connected to MongoDB Atlas!")
    print("Collections found:", db.list_collection_names())
    app.run(host="127.0.0.1", port=5000, debug=True)