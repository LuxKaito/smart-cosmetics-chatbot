"""Nơi lưu ảnh của các lần phân tích da: Cloudflare R2 (khi `.env` có đủ R2_*). Thư mục trên máy (SKIN_PHOTO_DIR) chỉ
dùng khi đặt rõ biến này (bộ test, chạy offline); thiếu cả hai thì báo lỗi, không tự ghi ảnh khách ra ổ đĩa.

Khoá ảnh: `<chủ>/<mã lần phân tích>.jpg` (ảnh thẳng) hoặc `<chủ>/<mã>-<tên ảnh>.jpg`; `<chủ>` = mã khách hoặc `guest_<id>`.
Trên R2 mọi khoá nằm dưới tiền tố R2_PREFIX (mặc định `chatbot/skin-photos`), vì bucket `luxberry` dùng chung với
media của cửa hàng (`shop/...`). Bucket R2 để RIÊNG TƯ (không bật truy cập công khai): ảnh khuôn mặt chỉ được đọc qua API, đúng chủ của nó.
R2 dùng API tương thích S3 (boto3) theo tài liệu Cloudflare: endpoint `https://<account id>.r2.cloudflarestorage.com`,
region "auto", khoá API token "Object Read & Write" giới hạn trong một bucket.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Protocol

from chatbot.core.config import get_settings


def photo_key(owner: str, analysis_id: str, pose: str = "front") -> str:
    folder = owner.replace(":", "_")                                       # `guest:ab12` -> `guest_ab12` (Windows cấm dấu ":")
    return f"{folder}/{analysis_id}.jpg" if pose == "front" else f"{folder}/{analysis_id}-{pose}.jpg"


class PhotoStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes | None: ...
    def delete(self, key: str) -> None: ...
    def move(self, src: str, dst: str) -> bool: ...


class LocalPhotoStore:
    def __init__(self, root: Path):
        self.root = Path(root)

    def put(self, key: str, data: bytes) -> None:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes | None:
        path = self.root / key
        return path.read_bytes() if path.is_file() else None

    def delete(self, key: str) -> None:
        path = self.root / key
        path.unlink(missing_ok=True)
        if path.parent.is_dir() and not any(path.parent.iterdir()):        # không để lại thư mục rỗng (khách vãng lai)
            path.parent.rmdir()

    def move(self, src: str, dst: str) -> bool:
        data = self.get(src)
        if data is None:
            return False
        self.put(dst, data)
        self.delete(src)
        return True


class R2PhotoStore:
    def __init__(self, account_id: str, bucket: str, access_key_id: str, secret_access_key: str, prefix: str = ""):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        self.prefix = prefix.strip("/")
        # Thử lại kiểu "standard" của botocore (lỗi mạng tạm thời, mất kết nối) và giới hạn thời gian chờ mỗi lần gọi.
        config = Config(retries={"max_attempts": 5, "mode": "standard"}, connect_timeout=5, read_timeout=20)
        self.client = boto3.client(service_name="s3", endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
                                   aws_access_key_id=access_key_id, aws_secret_access_key=secret_access_key,
                                   region_name="auto", config=config)           # boto3 bắt buộc có region, R2 không dùng

    def _key(self, key: str) -> str:
        """Khoá thật trên bucket: thêm thư mục của chatbot; khoá lưu trong database giữ dạng `<chủ>/<mã>.jpg`."""
        return f"{self.prefix}/{key}" if self.prefix else key

    def put(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=self._key(key), Body=data, ContentType="image/jpeg")

    def get(self, key: str) -> bytes | None:
        from botocore.exceptions import ClientError

        try:
            return self.client.get_object(Bucket=self.bucket, Key=self._key(key))["Body"].read()
        except ClientError as e:
            if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
                return None
            raise

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._key(key))

    def move(self, src: str, dst: str) -> bool:
        """S3 / R2 không có lệnh đổi tên: chép sang khoá mới rồi xoá khoá cũ."""
        from botocore.exceptions import ClientError

        try:
            self.client.copy_object(Bucket=self.bucket, Key=self._key(dst), CopySource={"Bucket": self.bucket, "Key": self._key(src)})
        except ClientError as e:
            if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
                return False
            raise
        self.delete(src)
        return True


def r2_configured() -> bool:
    s = get_settings()
    return all((s.r2_account_id, s.r2_bucket, s.r2_access_key_id, s.r2_secret_access_key))


@lru_cache(maxsize=1)
def get_photo_store() -> PhotoStore:
    s = get_settings()
    if r2_configured():
        return R2PhotoStore(s.r2_account_id, s.r2_bucket, s.r2_access_key_id, s.r2_secret_access_key, s.r2_prefix)
    if s.skin_photo_dir is not None:
        return LocalPhotoStore(s.skin_photo_dir)
    raise RuntimeError("Chưa cấu hình R2_ACCOUNT_ID / R2_BUCKET / R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY trong .env: "
                       "ảnh phân tích da chỉ lưu trên Cloudflare R2 (bucket luxberry, thư mục R2_PREFIX).")
