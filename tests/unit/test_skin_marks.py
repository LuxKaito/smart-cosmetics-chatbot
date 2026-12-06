"""Vết thâm đỏ / thâm đen: đo màu so với vùng da xung quanh (chatbot.skin.marks)."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from chatbot.skin.marks import detect_marks

SKIN = (205, 160, 138)


def skin(size: int = 800) -> Image.Image:
    """Ảnh cận da: màu da đều, có chút nhiễu như ảnh thật."""
    rng = np.random.default_rng(0)
    px = np.asarray(Image.new("RGB", (size, size), SKIN), dtype=np.int16) + rng.integers(-3, 4, (size, size, 3))
    return Image.fromarray(np.clip(px, 0, 255).astype(np.uint8))


def with_spot(color, box, blur=2) -> Image.Image:
    img = skin()
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse(box, fill=(*color, 255))
    img.paste(layer.filter(ImageFilter.GaussianBlur(blur)), (0, 0), layer.filter(ImageFilter.GaussianBlur(blur)))
    return img


def test_even_skin_has_no_marks():
    assert detect_marks(skin()) == []


def test_a_faint_red_patch_is_outlined_as_a_red_mark():
    """a* cao hơn nền ~7: cỡ các mảng thâm đỏ đo được trên ảnh selfie thật (4–8)."""
    marks = detect_marks(with_spot((212, 152, 136), (380, 380, 420, 420)))
    assert [m["kind"] for m in marks] == ["red"]
    xs, ys = np.asarray(marks[0]["outline"]).T
    assert 0.46 < np.mean(xs) < 0.54 and 0.46 < np.mean(ys) < 0.54          # khoanh đúng chỗ (toạ độ chuẩn hoá)


def test_a_lip_red_patch_is_far_too_red_to_be_a_mark():
    assert detect_marks(with_spot((200, 70, 80), (380, 380, 430, 430))) == []


def test_a_red_patch_already_circled_as_acne_is_not_outlined_again():
    img = with_spot((212, 152, 136), (380, 380, 420, 420))
    assert detect_marks(img, acne_boxes=[(370, 370, 430, 430)]) == []


def test_a_small_brown_spot_is_a_dark_mark():
    marks = detect_marks(with_spot((150, 112, 85), (390, 390, 412, 412), blur=1))
    assert [m["kind"] for m in marks] == ["dark"]


def test_only_the_strongest_marks_are_shown():
    """Ảnh cận từng hiện 34 vết thâm (nhiều chỗ chỉ là bóng đổ cạnh mũi): chỉ giữ các vết đậm nhất."""
    from chatbot.skin.marks import MAX_MARKS

    assert MAX_MARKS == 12
