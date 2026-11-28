"""Tool tra thông tin công khai của cửa hàng: giao hàng, khuyến mãi (voucher), đổi trả, thanh toán, liên hệ.

Dữ liệu là cài đặt và nội dung do admin sửa (chatbot.core.shop_content); không cần đăng nhập, không có dữ liệu riêng của khách.
"""
from __future__ import annotations

from langchain.tools import tool

from chatbot.core import shop_content

_NO_DATA = ("Hiện hệ thống CHƯA đọc được thông tin {what} của cửa hàng. Nói khách là chưa có thông tin chính xác và mời liên hệ CSKH; "
            "không tự nêu con số hay điều kiện nào.")
_WHAT = {"giao_hang": "giao hàng", "khuyen_mai": "voucher / khuyến mãi", "doi_tra": "đổi trả", "thanh_toan": "thanh toán",
         "lien_he": "liên hệ"}


@tool
def get_shop_policies(topic: str = "tat_ca") -> str:
    """Thông tin CHÍNH THỨC của cửa hàng, lấy từ trang Cài đặt và nội dung do cửa hàng đăng:
    - giao_hang: phí giao nội thành / toàn quốc, ngưỡng miễn phí giao hàng, số ngày giao dự kiến;
    - khuyen_mai: các voucher / mã giảm giá ĐANG CHẠY (mức giảm, đơn tối thiểu, hạn dùng) — rỗng thì nói hiện chưa có voucher;
    - doi_tra: chính sách đổi trả / hoàn hàng (điều kiện, thời hạn, quy trình);
    - thanh_toan: phương thức thanh toán đang nhận (COD, chuyển khoản QR…);
    - lien_he: hotline, email, giờ mở cửa, địa chỉ;
    - tat_ca: tất cả các mục trên.
    Gọi khi khách hỏi phí ship / freeship / bao lâu nhận hàng, voucher / mã giảm giá / khuyến mãi, đổi trả / hoàn hàng, cách thanh toán,
    hotline. Trả lời ĐÚNG nội dung tool trả về; không hứa ưu đãi hay điều kiện nào ngoài đó.

    Args:
        topic: giao_hang | khuyen_mai | doi_tra | thanh_toan | lien_he | tat_ca.
    """
    key = (topic or "tat_ca").strip().lower()
    topics = shop_content.TOPICS if key not in shop_content.TOPICS else (key,)
    parts = []
    for t in topics:
        text = shop_content.topic_text(t)
        parts.append(text if text else _NO_DATA.format(what=_WHAT[t]))
    return "\n\n".join(parts)
