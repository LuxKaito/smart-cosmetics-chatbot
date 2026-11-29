import os


def use_local_bff() -> None:
    """Bộ đánh giá chạy trên máy (ngoài Docker), nên BFF của cửa hàng nằm ở cổng 3300 của máy chứ không phải tên service `bff` của
    mạng compose (giá trị mặc định của SHOP_API_URL). Gọi TRƯỚC khi `chatbot` đọc cấu hình; chỉ đặt khi cả biến môi trường lẫn
    `.env` đều chưa khai (biến môi trường đè `.env`). Dùng 127.0.0.1 chứ không dùng localhost: trên Windows localhost thử IPv6 (::1)
    trước, mỗi request tới BFF chờ ~17 s rồi mới sang IPv4 — vượt hạn chờ của client nên Cài đặt cửa hàng và lịch hẹn đọc không được.
    Không chạy lúc import gói `evals` để bộ test (vốn import evals.grading) không bị đổi môi trường."""
    env = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if "SHOP_API_URL" not in os.environ and not (os.path.exists(env) and any(
            line.strip().startswith("SHOP_API_URL=") for line in open(env, encoding="utf-8"))):
        os.environ["SHOP_API_URL"] = "http://127.0.0.1:3300/api/v1"
