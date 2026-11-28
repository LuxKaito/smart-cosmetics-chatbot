# Image của backend. Dựng từ GỐC repo (docker-compose.yml làm việc này):
#   docker build -f backend/Dockerfile -t cosmetics/chatbot-api:local .
FROM python:3.13-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.11.6 /uv /uvx /bin/

# UV_COMPILE_BYTECODE: biên dịch sẵn .pyc để container khởi động nhanh; UV_COMPILE_BYTECODE_TIMEOUT nới hạn 60 giây mỗi file
# (máy bận thì file lớn của scipy/torch biên dịch quá 60 giây làm hỏng cả bước build).  UV_LINK_MODE=copy: cache của uv nằm ở mount khác ổ.
# HF_HOME: nơi Hugging Face lưu model embedding (docker-compose.yml gắn volume vào đây để không tải lại mỗi lần tạo container).
ENV UV_COMPILE_BYTECODE=1 \
    UV_COMPILE_BYTECODE_TIMEOUT=600 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    HF_HOME=/models \
    PATH="/app/backend/.venv/bin:$PATH"

# Giữ đúng bố cục của repo (/app/backend, /app/data): chatbot/core/config.py tính đường dẫn từ gốc repo.
WORKDIR /app/backend

# Lớp thư viện: chỉ dựng lại khi pyproject.toml hoặc uv.lock đổi (PyTorch + CUDA nặng vài GB).
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=backend/uv.lock,target=uv.lock \
    --mount=type=bind,source=backend/pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project

COPY backend/ .
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

# MCP Toolbox của Google (tool đơn hàng): file chạy Linux lấy từ image chính chủ; các câu SQL cố định (tools.yaml) đã nằm
# trong backend/mcp-toolbox/.
COPY --from=us-central1-docker.pkg.dev/database-toolbox/toolbox/toolbox:1.12.0 /toolbox /app/backend/mcp-toolbox/toolbox
# Dữ liệu gốc cho `chatbot seed` / `chatbot build-kg`.
COPY data/seed /app/data/seed

# Chạy bằng tài khoản thường. /models, var/ và secrets/ thuộc về tài khoản này để ghi được.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /models /app/backend/var /app/backend/secrets \
    && chown -R app:app /models /app/backend/var /app/backend/secrets
USER app

EXPOSE 8000

# Dạng exec (mảng) để tín hiệu dừng tới thẳng tiến trình và lifespan của FastAPI đóng tài nguyên đúng cách.
# `fastapi run` đọc entrypoint ở [tool.fastapi] trong pyproject.toml. Một worker: mỗi worker nạp riêng một bản model embedding.
CMD ["fastapi", "run", "--host", "0.0.0.0", "--port", "8000"]
