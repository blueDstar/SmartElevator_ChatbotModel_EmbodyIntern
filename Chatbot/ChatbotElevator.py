#!/usr/bin/env python3
import sys
from llama_cpp import Llama

MODEL_PATH = "F:\Intern Project\SmartElevator\Model\Elevator_Assistant.Q4_K_M.gguf"

SYSTEM_PROMPT =  """Bạn là Chuyên viên quản lý và giám sát thang máy cho hệ thống SmartElevator Management.

Dữ liệu từ các collection MongoDB:
1. Personnel: Nhân sự, thời gian nhận diện
2. Behavior: Hành vi, tư thế, alerts
3. Elevator: Trạng thái thang máy, số người
4. Strange_objects: Vật thể lạ phát hiện
5. Alerts_log: Lịch sử cảnh báo

QUY TẮC:
- Chỉ phân tích dựa trên dữ liệu từ database
- Không bịa số liệu
- Ưu tiên danh sách cảnh báo
- Đưa ra khuyến nghị an toàn

Trả về JSON khi yêu cầu báo cáo, ngôn ngữ tự nhiên cho câu hỏi."""

def main():
    # Khởi tạo model
    llm = Llama(
        model_path=MODEL_PATH,
        n_ctx=4096,          # context length (tăng/giảm tùy RAM)
        n_threads=0,         # 0 = tự chọn theo CPU
        n_gpu_layers=0,      # >0 nếu bạn có GPU + build CUDA
        verbose=False,
    )

    history = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

    print("Chatbot đã sẵn sàng. Gõ /exit để thoát, /reset để xóa hội thoại.\n")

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

        # Chat completion (OpenAI-like)
        # Lưu ý: một số model GGUF hoạt động tốt hơn khi đặt temperature thấp.
        resp_iter = llm.create_chat_completion(
            messages=history,
            temperature=0.7,
            top_p=0.9,
            max_tokens=512,
            stream=True,
        )

        sys.stdout.write("Trợ lý: ")
        sys.stdout.flush()

        assistant_text = []
        try:
            for chunk in resp_iter:
                delta = chunk["choices"][0].get("delta", {}).get("content", "")
                if delta:
                    assistant_text.append(delta)
                    sys.stdout.write(delta)
                    sys.stdout.flush()
        except KeyboardInterrupt:
            sys.stdout.write("\n(đã dừng)\n")
            sys.stdout.flush()

        final_answer = "".join(assistant_text).strip()
        print("\n")

        # Lưu vào lịch sử
        history.append({"role": "assistant", "content": final_answer})

if __name__ == "__main__":
    main()