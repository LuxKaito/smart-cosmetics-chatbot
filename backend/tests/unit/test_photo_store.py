"""Nơi lưu ảnh phân tích da: khoá ảnh và bản lưu trên máy (bản R2 dùng cùng giao diện, đo bằng lệnh skin-photos-to-r2)."""
from chatbot.skin.photo_store import LocalPhotoStore, photo_key


def test_keys_are_per_owner_and_safe_for_guests():
    assert photo_key("KH0007", "SA-1") == "KH0007/SA-1.jpg"
    assert photo_key("guest:ab12", "SA-1", "close-2") == "guest_ab12/SA-1-close-2.jpg"


def test_local_store_put_get_move_delete(tmp_path):
    store = LocalPhotoStore(tmp_path)
    store.put("guest_x/SA-1.jpg", b"jpeg")
    assert store.get("guest_x/SA-1.jpg") == b"jpeg" and store.get("guest_x/none.jpg") is None
    assert store.move("guest_x/SA-1.jpg", "KH0007/SA-1.jpg") is True
    assert store.get("KH0007/SA-1.jpg") == b"jpeg" and not (tmp_path / "guest_x").exists()   # thư mục rỗng được dọn
    assert store.move("guest_x/SA-1.jpg", "KH0007/SA-2.jpg") is False
    store.delete("KH0007/SA-1.jpg")
    assert not (tmp_path / "KH0007").exists()
