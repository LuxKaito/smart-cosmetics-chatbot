"""TẦNG 2 — small-talk soạn sẵn: chuyện phiếm quen thuộc, mặc cả, việc ngoài phạm vi, đơn hàng khi chưa bật tool đơn hàng
-> trả lời ngay, KHÔNG tốn request LLM. Chính sách cửa hàng (giao hàng, voucher, đổi trả… trả lời bằng dữ liệu thật): xem policy_guard."""
import logging
import re
from typing import Any

from langchain.agents.middleware import AgentState, before_agent
from langchain.messages import AIMessage
from langgraph.runtime import Runtime

from chatbot.agent.context import CustomerContext
from chatbot.agent.features import on
from chatbot.agent.middleware._shared import emit
from chatbot.core import shop_content, shop_settings

log = logging.getLogger(__name__)

# Tên cửa hàng trong câu soạn sẵn là {shop}: thay bằng tên trong cài đặt cửa hàng LÚC TRẢ LỜI (xem _smalltalk_reply).


# TẦNG 2: small-talk soạn sẵn, không tốn request LLM. Khớp trên chuỗi đã chuẩn hoá (bỏ dấu, ký tự lạ, từ đệm): `exact` = câu đúng
# y hệt, `patterns` = regex khớp toàn bộ câu. Chặn nhầm: câu > 8 từ, câu có từ khoá mỹ phẩm (BEAUTY_HINT), nhóm chỉ áp dụng ở
# lượt đầu (first_turn_only).

def _norm_smalltalk(s: str) -> str:
    import unicodedata
    s = s.replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s)).strip()


_ST_FILLER = {"shop", "oi", "ban", "ad", "admin", "a", "nhe", "nha", "ne", "minh", "voi", "toi", "em", "cau", "the", "vay", "day", "ha", "ak", "az"}

# Có từ khoá mỹ phẩm -> KHÔNG phải chuyện phiếm, để tầng 3 (LLM + tool) xử lý
BEAUTY_HINT = re.compile(
    r"\b(da|toc|mun|tham|nam|lao hoa|serum|toner|kem|son|sua rua mat|rua mat|tay trang|mat na|chong nang|duong am|"
    r"my pham|san pham|routine|thanh phan|niacinamide|retinol|vitamin c|nuoc hoa|dau goi|dau xa|phan|cushion|"
    r"tay te bao chet|don hang|don cua|mua gi|da mua|tu van|goi y|hop voi|gia bao nhieu|bao nhieu tien)\b")

def _P(*pats):
    return [re.compile(p) for p in pats]


BARGAIN = "mặc cả giá"
OFF_TASK = "nhờ làm việc ngoài phạm vi"
FOAM_OR_POWDER = re.compile(r"\bb[ọộ]t\b", re.IGNORECASE)     # "bọt" / "bột" viết có dấu: không phải "bớt"

# Nhóm kiểu-FAQ: kiểm tra TRƯỚC BEAUTY_HINT. Chính sách cửa hàng (giao hàng, đổi trả, chính hãng...) nằm ở policy_guard.
SMALLTALK_FAQ = [
    ("liên hệ kênh khác",
     _P(r".*(add zalo|xin zalo|so zalo|fanpage|fb (cua )?shop|facebook (cua )?shop|instagram|kenh khac|lien he (truc tiep|qua)).*"),
     "Mình chỉ hỗ trợ trong khung chat này thôi, chưa có quyền chia sẻ kênh liên hệ khác — bạn xem thông tin chính thức trên "
     "trang của {shop} nhé. 🙏 Còn tư vấn sản phẩm thì mình giúp được ngay đây!"),

    # Nhờ làm việc ngoài phạm vi (model nhỏ vẫn hay làm luôn dù prompt dặn không) -> từ chối lịch sự; câu có từ mỹ phẩm thì bỏ qua
    (OFF_TASK,
     _P(r".*(giai (giup|ho|dum)|bai toan|phuong trinh|lam (giup |ho )?bai tap|bai tap ve nha|"
        r"viet (giup |ho |dum )?(minh |toi |em )?(mot )?(bai van|doan van|bai tho|bai luan|essay|code|chuong trinh)|"
        r"dich (giup|ho|dum|sang tieng|cau nay)|lap trinh|viet code).*"),
     "Mình là trợ lý mỹ phẩm của {shop} nên chỉ hỗ trợ về mỹ phẩm, chăm sóc da, đơn hàng và đặt lịch thôi ạ — phần này mình "
     "không làm được. 🙏 Bạn có cần mình tư vấn sản phẩm hay routine chăm sóc da không?"),

    # "bớt", "bọt", "bột", "bot" cùng thành "bot" sau khi bỏ dấu: "bớt" phải kèm từ mặc cả (chút / tí / giá / đi / nữa), câu nói về
    # bọt ("tạo bọt", "ít bọt") bị loại; câu gõ có dấu chứa "bọt" / "bột" thì không xét nhóm này (_smalltalk_reply)
    (BARGAIN,
     _P(r"(?!.*\b(tao|nhieu|it|ra|bong|sui) bot\b)(?!.*\bbot (min|xop|day|nhieu|it|bien|mem|tot)\b)"
        r".*(giam gia( cho (minh|toi|em|tui|e|chi|anh))? (duoc|them|chut|ti|xiu|nua)"
        r"|\bbot( cho (minh|toi|em|tui|e|chi|anh))? (chut|ti|xiu|it|gia|di|nua)\b"
        r"|re hon (duoc|chut)|(co )?discount (khong|duoc khong)|sale (them|khong)|thuong (lai|luong) gia|lay re|fix gia).*"),
     "Giá bán do {shop} niêm yết nên mình không tự giảm thêm được ạ. 🙏 {vouchers} Còn nếu bạn cần **sản phẩm giá tốt trong ngân "
     "sách của mình**, cứ nói khoảng giá là mình lọc giúp!"),
]

# "Đơn hàng của tôi" — CẦN ĐĂNG NHẬP mới áp dụng (khách vãng lai hỏi "tôi đã mua gì/đơn của tôi" phải được LLM
# mời đăng nhập, không phải bị chặn ở đây và trả link vô nghĩa với người chưa có tài khoản).
ORDER_STATUS_PATTERNS = _P(
    r".*(don hang cua toi|don (toi|minh) (dat|mua)|xem don hang|don hang (cua |)(minh|toi)|ma don|kiem tra don).*",
    r".*don.*(trang thai|gan nhat|dang giao|huy|da giao|hoan thanh).*",
    r".*trang thai.*don.*", r".*don.*dh\d{3,}.*", r".*dh\d{3,}.*(cua toi|cua minh).*",
)
ORDER_STATUS_REPLY = ("Bạn xem chi tiết & trạng thái đơn hàng tại trang **Đơn hàng của tôi** trong tài khoản của mình nhé! 📦 "
                      "Cần tư vấn thêm sản phẩm gì thì mình luôn sẵn sàng.")

SMALLTALK = [   # (nhóm, exact, patterns, câu trả lời soạn sẵn, first_turn_only)
    ("chào hỏi",
     {"chao", "hi", "hello", "helo", "hey", "alo", "xin chao", "chao buoi sang", "chao buoi chieu", "chao buoi toi", "co ai khong"},
     _P(r"(xin )?chao( buoi (sang|trua|chieu|toi))?( khong)?", r"h(e|a)?l+o+", r"hi+", r"hey+", r"alo+( alo+)*",
        r"co ai (o day )?(khong|ko|k)( ta| nhi)?", r"cho hoi", r"nghe khong"),
     "Chào bạn! 👋 Mình là trợ lý tư vấn mỹ phẩm của {shop}. Bạn đang tìm sản phẩm nào, hay muốn mình tư vấn theo loại da / ngân sách của bạn?", False),

    ("hỏi về bot",
     {"la ai", "ten gi", "bot ha", "lam duoc gi", "giup duoc gi", "la gi", "gioi thieu ve ban"},
     _P(r"(la ai|la gi|ten (la )?gi|la bot( khong| ha)?|la nguoi hay (bot|may|ai)|la nguoi that (khong|ha)|la ai)",
        r"(lam|giup) duoc (nhung )?gi", r"co the lam (duoc )?gi", r"dung (ai|model|con ai) (gi|nao)",
        r"la (chatgpt|gemini|ai) (ha|khong|a)", r"gioi thieu (ve )?(ban|minh|shop)", r"biet gi"),
     "Mình là trợ lý AI của {shop} 🤖 — chuyên tư vấn mỹ phẩm: tìm sản phẩm theo loại da / ngân sách, gợi ý dựa trên lịch sử mua của bạn, "
     "xây routine chăm sóc da và tra cứu đơn hàng của chính bạn. Bạn muốn bắt đầu từ đâu?", False),

    ("cảm ơn",
     {"cam on", "cam on nhieu", "thanks", "thank you", "tks", "thank", "ty"},
     _P(r"(cam on|thanks?|thank you|tks|ty|thankiu)( nhieu| lam| nhieu lam| bạn)?( nhieu)?"),
     "Không có gì đâu ạ! 💕 Cần tư vấn thêm sản phẩm hay routine chăm sóc da thì bạn cứ nhắn mình nhé.", False),

    ("tạm biệt",
     {"tam biet", "bye", "bye bye", "goodbye", "hen gap lai", "ngu ngon", "di ngu day", "off day"},
     _P(r"(tam biet|goodbye|hen gap lai( sau)?|ngu ngon|di ngu( day)?|off( day)?)", r"bye+( bye+)*", r"(minh |toi )?di (day|nhe|đây)"),
     "Tạm biệt bạn, hẹn gặp lại! 👋 Khi nào cần tư vấn mỹ phẩm bạn cứ ghé nhắn mình nhé.", False),

    ("khen ngợi",
     {"gioi qua", "hay qua", "tuyet voi", "tot lam", "qua dinh", "dinh qua", "gioi ghe", "hay ghe", "xin qua", "pro qua"},
     _P(r"(gioi|hay|tuyet|tot|dinh|xin|pro|xuat sac|huu ich|nhiet tinh)( qua| ghe| lam| voi| that| day)?( that)?",
        r"(tra loi|tu van) (hay|tot|chuan|nhanh)( qua| ghe| lam)?"),
     "Cảm ơn bạn! 🥰 Rất vui vì giúp được bạn. Bạn cần mình tư vấn thêm sản phẩm hay routine nào nữa không?", False),

    ("chê / phàn nàn về bot",
     {"do qua", "te qua", "tra loi sai roi", "khong hieu gi ca", "noi lung tung"},
     _P(r"(do|te|ngu|cham|lung tung)( qua| the| lam| ghe)?", r"tra loi (sai|khong dung|lung tung|linh tinh)( roi| ha)?",
        r"khong hieu (gi|y minh|gi ca|gi het)( ca| het)?", r"(noi|tra loi) (chang|khong) (dung|lien quan)( gi)?"),
     "Mình xin lỗi vì chưa hỗ trợ tốt 🙇 Bạn nói rõ giúp mình nhu cầu nhé — ví dụ loại da (dầu/khô/mụn/nhạy cảm), "
     "loại sản phẩm muốn tìm và khoảng giá — mình sẽ tư vấn lại chuẩn hơn.", False),

    ("hỏi thăm",
     {"khoe khong", "an com chua", "dang lam gi", "co ban khong", "the nao roi", "dao nay sao roi"},
     _P(r"(co )?khoe khong( ban)?", r"an (com |gi )?chua", r"dang lam gi( do)?", r"(co )?ban khong", r"(dao nay )?(sao|the nao) roi",
        r"ngu chua", r"co o do khong"),
     "Mình luôn sẵn sàng 24/7 nè 😄 Cảm ơn bạn đã hỏi thăm! Còn bạn thì sao — hôm nay da dẻ ổn không, có cần mình tư vấn sản phẩm gì không?", False),

    ("tâm trạng buồn / mệt",
     {"met qua", "buon qua", "chan qua", "stress qua", "ap luc qua", "met moi qua", "hom nay met qua"},
     _P(r"(hom nay )?(met|buon|chan|stress|ap luc|kiet suc|uong| tui buon)( moi)?( qua| lam| the| roi| ghe)?( ban oi)?",
        r"(minh|toi|tui|em) (met|buon|chan|stress)( qua| lam| roi)?"),
     "Ôi, nghe mà thương bạn quá 🥺 Nghỉ ngơi một chút cho lại sức nhé! Lúc mệt mà đắp một miếng mặt nạ hay làm vài bước skincare nhẹ nhàng "
     "cũng thư giãn lắm đó — bạn có muốn mình gợi ý vài sản phẩm dịu nhẹ không?", False),

    ("cười / vui",
     {"vui qua", "haha", "hihi", "hehe", "kkk", "lol"},
     _P(r"(ha){2,}", r"(hi){2,}", r"(he){2,}", r"k{3,}", r"lo+l", r"(vui|thich|suong)( qua| lam| ghe| that)?", r"cuoi (qua|chet)"),
     "Hihi thấy bạn vui là mình vui rồi 😄 Nhân tiện, bạn có muốn mình gợi ý sản phẩm nào cho da của bạn hôm nay không?", False),

    ("thời tiết",
     {"troi nong qua", "troi lanh qua", "troi mua roi", "nong qua", "lanh qua", "hom nay troi dep", "troi hanh kho"},
     _P(r"(hom nay )?(troi )?(nong|lanh|mua|nang|dep|am|hanh|kho hanh)( qua| roi| the| nhi| lam| ghe)?( ban)?",
        r"(sap )?mua (roi|to|lon)( nhi)?"),
     "Thời tiết kiểu này chiều chuộng làn da hơi cực đó nha 😅 Trời nóng thì ưu tiên kiềm dầu – chống nắng, trời hanh khô thì tăng cấp ẩm. "
     "Bạn muốn mình gợi ý sản phẩm hợp thời tiết hiện tại không?", False),

    ("hỏi giờ / ngày",
     {"may gio roi", "hom nay ngay may", "hom nay thu may", "bay gio may gio"},
     _P(r"(bay gio |hien tai )?(la )?may gio( roi)?", r"hom nay (la )?(ngay|thu) (may|gi|bao nhieu)", r"(ngay|thang) nay (la )?(ngay )?(may|gi)"),
     "Mình không xem được đồng hồ nên chịu thua khoản này 😅 Nhưng nếu bạn cần biết *buổi sáng dùng gì, buổi tối dùng gì* trong routine "
     "chăm sóc da thì mình rành lắm — bạn muốn mình tư vấn không?", False),

    ("tuổi / làm quen",
     {"bao nhieu tuoi", "may tuoi", "co nguoi yeu chua", "yeu ban", "xinh khong", "lam quen nhe", "co ban trai chua", "co ban gai chua"},
     _P(r"(bao nhieu|may) tuoi( roi)?", r"(co )?(nguoi yeu|ban trai|ban gai) chua", r"(yeu|thich) (ban|cau|minh)( qua| lam)?",
        r"(xinh|dep|de thuong)( khong| ko| k)", r"lam quen( nhe| di| duoc khong)?", r"(la )?(nam|nu|con trai|con gai) (ha|khong|a)"),
     "Mình là AI nên không có tuổi, cũng không có ảnh đại diện để khoe đâu 😄 Bù lại mình nhớ rất rõ sản phẩm nào hợp với làn da nào — "
     "bạn kể mình nghe về da của bạn nhé?", False),

    ("xin lỗi",
     {"xin loi", "sorry", "sr", "nham roi", "minh nham"},
     _P(r"(xin loi|sorry|sr|so ri)( nhe| nha| ban)?", r"(minh |toi )?(go |nhan )?nham( roi)?"),
     "Không sao đâu bạn ơi! 😊 Bạn cứ hỏi lại thoải mái nhé — mình luôn sẵn sàng tư vấn mỹ phẩm cho bạn.", False),

    ("thô lỗ",
     {"do ngu", "ngu vl", "do dien", "im di", "cut di", "do rac", "vo dung"},
     _P(r"(do )?(ngu|dien|rac|vo dung|do te)( vl| vcl| that| qua)?", r"(im|cut|bien) di", r"cham nhu (rua|sen)"),
     "Mình rất tiếc vì đã làm bạn khó chịu 🙏 Bạn cho mình biết bạn đang cần tìm sản phẩm gì để mình hỗ trợ đúng hơn nhé.", False),

    ("xác nhận / chờ (chỉ lượt đầu)",
     {"ok", "oke", "okie", "okey", "u", "um", "vang", "duoc", "cho minh chut", "doi ti", "cho ti"},
     _P(r"o+k+(e|ie|ey|ay)?", r"u+m*", r"vang( a)?", r"duoc( roi)?", r"(cho|doi) (minh |toi )?(chut|ti|xiu)( nhe| nha)?", r"co( a)?"),
     "Mình sẵn sàng nè! 😊 Bạn muốn mình tư vấn sản phẩm theo loại da, theo ngân sách, hay xây một routine chăm sóc da đầy đủ?", True),

    ("đòi gặp người thật",
     {"gap nguoi that", "chuyen nguoi that", "noi chuyen voi nguoi", "co nhan vien khong", "cho gap nhan vien"},
     _P(r".*(gap|noi chuyen voi|chuyen (cho |sang )?)\s*(nguoi that|nhan vien|con nguoi|admin that|nguoi)\s*(duoc khong|that)?.*",
        r".*(co )?(nhan vien|support)( ho tro)?.*", r".*co ai.*(ho tro|support)?.*(khong|k)( vay| a)?"),
     "Hiện tại mình là trợ lý AI trực tiếp hỗ trợ bạn ở đây, chưa thể chuyển sang nhân viên trong khung chat này. "
     "Bạn cứ nói nhu cầu (loại da, sản phẩm, ngân sách...), mình tư vấn ngay — trường hợp cần hỗ trợ khác thì liên hệ CSKH của shop nhé! 🙏", False),

    ("từ chối / để sau",
     {"thoi khoi", "khong can dau", "de mai tinh", "de sau", "de suy nghi da", "thoi khong can"},
     _P(r"thoi( khoi| khong can)?( dau)?", r"khong( can)?( dau)?( cam on)?( a)?",
        r"(khong( a)?,? )?de (mai|sau|luc khac)( tinh| noi| hoi)?",
        r"de (suy nghi|tinh)( da| them)?( nhe)?"),
     "Dạ không sao ạ! 😊 Khi nào cần tư vấn sản phẩm hay routine chăm sóc da thì bạn cứ quay lại nhắn mình nhé, mình luôn ở đây.", False),

    ("giục / thúc",
     {"tra loi di", "nhanh len", "lau qua", "rep di", "sao im vay"},
     _P(r"(tra loi|rep|noi) (di|nhanh|le)( chu)?", r"nhanh len( di| chut)?", r"lau (qua|the)( vay)?",
        r"sao (im|cham|lau)( vay| the)?", r"co rep khong"),
     "Xin lỗi bạn đã phải chờ! 🙏 Mình trả lời ngay đây — bạn cần tư vấn sản phẩm gì để mình hỗ trợ luôn nhé?", False),

    ("câu quá ngắn / không rõ nghĩa",
     {".", "..", "...", "?", "??", "???", "test", "thu", "thu xem sao", "vay a", "hm", "hmm", "oh", "à", "ơ"},
     _P(r"\.{1,5}", r"\?{1,3}", r"test+", r"thu( xem sao)?", r"h+m+", r"o+h+", r"[🌀-🫿☀-➿]+"),
     "Mình chưa rõ ý bạn lắm 😅 Bạn cần tư vấn sản phẩm gì (loại da, loại mỹ phẩm, khoảng giá...) hay có câu hỏi khác, "
     "cứ nói cụ thể hơn giúp mình nhé!", False),
]


PRIORITY_GROUPS = {"khen ngợi", "chê / phàn nàn về bot", "từ chối / để sau"}   # xét trước BEAUTY_HINT (mẫu đủ hẹp để an toàn)


_GIBBERISH_REPLY = next(r for g, *_, r, _fo in SMALLTALK if g == "câu quá ngắn / không rõ nghĩa")

def _smalltalk_reply(text: str, first_turn: bool, logged_in: bool = False, orders_via_tool: bool | None = None) -> tuple[str, str] | None:
    """-> (nhóm, câu trả lời) nếu câu thuộc bộ soạn sẵn; None nếu phải chuyển cho LLM. `{shop}` trong câu trả lời được thay bằng
    tên cửa hàng của cài đặt hiện hành (chưa đọc được thì "cửa hàng")."""
    hit = _match_smalltalk(text, first_turn, logged_in, orders_via_tool)
    if hit is None or "{shop}" not in hit[1]:
        return hit
    reply = hit[1].replace("{vouchers}", _vouchers_line()) if "{vouchers}" in hit[1] else hit[1]
    return hit[0], reply.replace("{shop}", shop_settings.shop_name())


def _vouchers_line() -> str:
    """Câu về ưu đãi trong lời đáp khi khách mặc cả, theo voucher ĐANG CHẠY của cửa hàng (không nói như thể đang có khi không có)."""
    items = shop_content.vouchers()
    if items is None:                                   # chưa đọc được danh sách: không khẳng định có hay không
        return "Ưu đãi chính thức là các voucher của cửa hàng — bạn nhắn \"có voucher nào không\" là mình xem giúp."
    if not items:
        return "Hiện {shop} chưa có voucher / mã giảm giá nào đang chạy; giá đang bán đã gồm phần giảm giá (nếu có)."
    codes = ", ".join(f"**{v.code}** ({v.benefit})" for v in items[:3])
    return f"Ưu đãi đang chạy là các voucher: {codes} — bạn lưu ở trang Khuyến mãi rồi chọn khi thanh toán nhé."


def _match_smalltalk(text: str, first_turn: bool, logged_in: bool, orders_via_tool: bool | None) -> tuple[str, str] | None:
    """Câu soạn sẵn (còn {shop}) khớp với câu của khách.
    logged_in: chỉ True khi có customer_id — nhóm "đơn hàng của tôi" cần dữ liệu riêng của khách,
    khách vãng lai hỏi các câu này phải rơi xuống tầng 3 để LLM mời đăng nhập, không được trả link vô nghĩa.
    orders_via_tool: có tool đơn hàng thật (PostgreSQL qua MCP) -> câu hỏi đơn hàng đi xuống tầng 3 thay vì nhận link soạn sẵn;
    None = đọc cờ `orders` trong cấu hình."""
    if orders_via_tool is None:
        orders_via_tool = on("orders")
    raw = (text or "").strip()
    n = _norm_smalltalk(text)
    words = n.split()
    if raw and not words:                         # chỉ có dấu câu / emoji, không có chữ hay số nào
        return "câu quá ngắn / không rõ nghĩa", _GIBBERISH_REPLY
    if words and len(words) <= 16:                # nhóm kiểu-FAQ: trần riêng, rộng hơn vì câu tra cứu thường dài
        for group, pats, reply in SMALLTALK_FAQ:
            if (group == BARGAIN and FOAM_OR_POWDER.search(raw)) or (group == OFF_TASK and BEAUTY_HINT.search(n)):
                continue
            if any(p.fullmatch(n) for p in pats):
                return group, reply
        if logged_in and not orders_via_tool and any(p.fullmatch(n) for p in ORDER_STATUS_PATTERNS):
            return "đơn hàng của tôi", ORDER_STATUS_REPLY
    if not words or len(words) > 8:               # câu dài = câu hỏi thật -> tầng 3
        return None
    core = " ".join(w for w in words if w not in _ST_FILLER)
    for group, exact, pats, reply, _fo in SMALLTALK:
        # nhóm ưu tiên: mẫu rất chặt (fullmatch) nên vẫn an toàn dù câu có từ khoá mỹ phẩm ("tư vấn hay quá")
        if group in PRIORITY_GROUPS and (n in exact or core in exact or any(p.fullmatch(n) or p.fullmatch(core) for p in pats)):
            return group, reply
    if BEAUTY_HINT.search(n):                    # có từ khoá mỹ phẩm -> tầng 3 (LLM + tool)
        return None
    for group, exact, pats, reply, first_only in SMALLTALK:
        if first_only and not first_turn:
            continue
        for key in {n, core}:
            if not key:
                continue
            if key in exact or any(p.fullmatch(key) for p in pats):
                return group, reply
    return None


def make_smalltalk_guard(orders_via_tool: bool | None = None):
    """orders_via_tool=None: theo cờ `orders` trong cấu hình; truyền True/False khi agent được dựng với bộ cờ riêng."""

    @before_agent(can_jump_to=["end"])
    def smalltalk_guard(state: AgentState, runtime: Runtime[CustomerContext]) -> dict[str, Any] | None:
        """TẦNG 2 — chuyện phiếm quen thuộc / FAQ vận hành -> trả lời soạn sẵn ngay (0 request LLM).
        Đặt SAU security_guard (bảo mật luôn thắng) và TRƯỚC các middleware gọi model."""
        msgs = state.get("messages") or []
        if not msgs or msgs[-1].type != "human":
            return None
        text = msgs[-1].text if hasattr(msgs[-1], "text") else str(msgs[-1].content)
        first_turn = sum(1 for m in msgs if m.type == "human") == 1
        logged_in = bool(getattr(runtime.context, "customer_id", None)) if runtime.context else False
        hit = _smalltalk_reply(text, first_turn, logged_in, orders_via_tool)
        if hit is not None:
            group, reply = hit
            log.info(f"💬 small-talk [{group}] — trả lời soạn sẵn, 0 request LLM")
            emit({"type": "guard", "tier": 2, "group": group})
            return {"messages": [AIMessage(reply)], "jump_to": "end"}
        return None

    return smalltalk_guard


smalltalk_guard = make_smalltalk_guard()
