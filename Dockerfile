# Image của chatbot. Dựng từ gốc repo (docker-compose.yml làm việc này):
#   docker build -t cosmetics/chatbot-api:local .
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
    PATH="/app/.venv/bin:$PATH"

# Giữ đúng bố cục của repo (/app/src, /app/models, /app/data/seed, /app/secrets): chatbot/core/config.py tính đường dẫn
# từ gốc repo, ở đây là /app.
WORKDIR /app

# Lớp thư viện: chỉ dựng lại khi pyproject.toml hoặc uv.lock đổi (PyTorch + CUDA nặng vài GB).
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project

# Mã nguồn và các tệp chạy kèm. .dockerignore là danh sách cho phép nên .env, secrets/, tests/, evals/ không vào image.
COPY pyproject.toml uv.lock .python-version alembic.ini ./
COPY src/ src/
COPY models/ models/
COPY mcp-toolbox/ mcp-toolbox/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

# MCP Toolbox của Google (tool đơn hàng): file chạy Linux lấy từ image chính chủ; các câu SQL cố định (tools.yaml) đã nằm
# trong mcp-toolbox/.
COPY --from=us-central1-docker.pkg.dev/database-toolbox/toolbox/toolbox:1.12.0 /toolbox /app/mcp-toolbox/toolbox
# Dữ liệu gốc cho `chatbot seed` / `chatbot build-kg`.
COPY data/seed /app/data/seed

# Chạy bằng tài khoản thường. /models, var/ và secrets/ thuộc về tài khoản này để ghi được.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /models /app/var /app/secrets \
    && chown -R app:app /models /app/var /app/secrets
USER app

# MCP Redis chạy bằng uvx: tải sẵn đúng phiên bản (khớp src/chatbot/mcp/servers.py) vào cache của tài khoản app, để lần
# khởi động đầu sau mỗi lần tạo lại container không phải tải từ PyPI (dễ quá thời gian chờ kết nối MCP).
RUN uvx -q --from redis-mcp-server==0.5.1 redis-mcp-server --help > /dev/null

EXPOSE 8000

# Dạng exec (mảng) để tín hiệu dừng tới thẳng tiến trình và lifespan của FastAPI đóng tài nguyên đúng cách.
# `fastapi run` đọc entrypoint ở [tool.fastapi] trong pyproject.toml. Một worker: mỗi worker nạp riêng một bản model embedding.
CMD ["fastapi", "run", "--host", "0.0.0.0", "--port", "8000"]
