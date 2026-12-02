import os

PAID_PREFIX = "beeknoee:"            # model gọi qua cổng Beeknoee (trả phí); tên không có tiền tố = key Google miễn phí
MODEL_VARS = ("GEMINI_CHAT_MODEL", "GEMINI_FALLBACK_MODEL", "EVALUATOR_MODEL")
ROUTE_VAR = "EVAL_ROUTE"             # "free" | "paid" — tuyến của tiến trình đo hiện tại (run.py đặt cho tiến trình con)


def _env_file_values() -> dict[str, str]:
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    out: dict[str, str] = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                out[key.strip()] = value.split(" #")[0].strip().strip('"').strip("'")
    return out


def use_free_models() -> str | None:
    """Chế độ đo `--free-first`: chỉ giữ model gọi bằng key Google MIỄN PHÍ trong cấu hình model của .env (bỏ các model `beeknoee:`),
    để lần đo không tốn tiền cho tới khi key miễn phí hết hạn mức ngày (lúc đó run.py chạy tiếp bằng đúng cấu hình .env, tức
    Beeknoee trước). Gọi TRƯỚC khi `chatbot` đọc cấu hình. Trả về cấu hình đã đặt để in ra, None nếu .env không có model miễn phí."""
    env = {**_env_file_values(), **{k: v for k, v in os.environ.items() if k in MODEL_VARS}}
    advisor = [m.strip() for m in (env.get("GEMINI_CHAT_MODEL", "") + "," + env.get("GEMINI_FALLBACK_MODEL", "")).split(",") if m.strip()]
    evaluator = [m.strip() for m in env.get("EVALUATOR_MODEL", "").split(",") if m.strip()]
    free_advisor = [m for m in dict.fromkeys(advisor) if not m.startswith(PAID_PREFIX)]
    free_eval = [m for m in dict.fromkeys(evaluator) if not m.startswith(PAID_PREFIX)]
    if not free_advisor or not free_eval:
        return None
    os.environ["GEMINI_CHAT_MODEL"], os.environ["GEMINI_FALLBACK_MODEL"] = free_advisor[0], ",".join(free_advisor[1:])
    os.environ["EVALUATOR_MODEL"] = ",".join(free_eval)
    return f"model chính {free_advisor[0]}, dự phòng {', '.join(free_advisor[1:]) or '—'}, Evaluator {', '.join(free_eval)}"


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
