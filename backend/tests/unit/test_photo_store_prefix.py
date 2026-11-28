"""Ảnh phân tích da trên R2 nằm dưới thư mục riêng của chatbot (bucket `luxberry` dùng chung với media của cửa hàng)."""
from __future__ import annotations

import boto3

from chatbot.skin.photo_store import R2PhotoStore, photo_key


class FakeS3:
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put_object(self, Bucket, Key, Body, ContentType):  # noqa: N803 — tên tham số theo boto3
        self.objects[Key] = Body

    def get_object(self, Bucket, Key):  # noqa: N803
        class Body:
            def __init__(self, data):
                self.data = data

            def read(self):
                return self.data

        return {"Body": Body(self.objects[Key])}

    def delete_object(self, Bucket, Key):  # noqa: N803
        self.objects.pop(Key, None)

    def copy_object(self, Bucket, Key, CopySource):  # noqa: N803
        self.objects[Key] = self.objects[CopySource["Key"]]


def make_store(monkeypatch, prefix: str) -> tuple[R2PhotoStore, FakeS3]:
    fake = FakeS3()
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: fake)
    return R2PhotoStore("acc", "luxberry", "id", "secret", prefix), fake


def test_keys_go_under_the_chatbot_folder(monkeypatch):
    store, fake = make_store(monkeypatch, "chatbot/skin-photos/")
    key = photo_key("KH0001", "abc")
    store.put(key, b"jpg")
    assert list(fake.objects) == ["chatbot/skin-photos/KH0001/abc.jpg"]
    assert store.get(key) == b"jpg"


def test_move_and_delete_keep_the_prefix(monkeypatch):
    store, fake = make_store(monkeypatch, "chatbot/skin-photos")
    store.put(photo_key("guest:ab12", "x1"), b"1")
    assert store.move(photo_key("guest:ab12", "x1"), photo_key("KH0002", "x1"))
    assert list(fake.objects) == ["chatbot/skin-photos/KH0002/x1.jpg"]
    store.delete(photo_key("KH0002", "x1"))
    assert fake.objects == {}


def test_empty_prefix_keeps_old_layout(monkeypatch):
    store, fake = make_store(monkeypatch, "")
    store.put(photo_key("KH0003", "y"), b"1")
    assert list(fake.objects) == ["KH0003/y.jpg"]
