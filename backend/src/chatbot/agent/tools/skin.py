"""Tool hồ sơ Phân tích da (khách hay gọi là "soi da") — đọc từ knowledge graph, customer_id lấy từ phiên đăng nhập."""
from langchain.tools import ToolRuntime, tool

from chatbot.agent.context import CustomerContext
from chatbot.agent.tools._shared import _cid, _json
from chatbot.knowledge.client import get_graph
from chatbot.knowledge.cypher.skin import MY_SKIN_PROFILE
from chatbot.memory.queries import MEM_KIND_LABELS, open_facts

SKIN_PAGE = "/skin"


@tool
def get_my_skin_profile(runtime: ToolRuntime[CustomerContext]) -> str:
    """Kết quả PHÂN TÍCH DA BẰNG AI (khách hay gọi là "soi da") gần nhất CỦA KHÁCH ĐANG ĐĂNG NHẬP: loại da, vấn đề da (mụn, dầu,
    khô, nhạy cảm, vùng da đỏ, nếp nhăn) kèm mức độ, lời giải thích, ROUTINE sáng / tối / hằng tuần đã dựng cho khách lúc phân
    tích, lưu ý dùng an toàn và xu hướng mụn qua các lần. Dùng khi khách hỏi "da tôi thế nào", "kết quả soi da / phân tích da",
    "routine theo kết quả soi da", "da tôi có đỡ mụn không".
    Chưa phân tích lần nào -> trả `has_analysis=false` và link trang Phân tích da để mời khách."""
    cid = _cid(runtime)
    if not cid:
        return _json({"logged_in": False, "has_analysis": False, "phan_tich_da_link": SKIN_PAGE,
                      "goi_y": "Khách chưa đăng nhập nên trợ lý không đọc được kết quả phân tích da. Nói rõ hai ý: (1) khách "
                               "phân tích da ngay tại trang Phân tích da, KHÔNG cần đăng nhập; (2) muốn lưu kết quả và để trợ "
                               "lý tư vấn theo kết quả thì đăng nhập."})
    rows = get_graph().query(MY_SKIN_PROFILE, params={"customer_id": cid})
    if not rows or not rows[0].get("analysis_id"):
        invite = ("Mời khách phân tích da tại trang Phân tích da (quét khuôn mặt hoặc tải ảnh ~1 phút) HOẶC đặt lịch soi da 1:1 tại "
                  "cửa hàng — hỏi khách muốn cách nào. Khách đang nhờ LÊN ROUTINE / gợi ý sản phẩm thì vẫn gọi build_my_routine "
                  "(tự suy loại da từ lịch sử mua) và trình bày routine trước, lời mời phân tích da để cuối.")
        # Tình trạng da khách tự kể (ghi nhớ dài hạn) vẫn là câu trả lời cho "da mình thuộc loại gì" khi chưa soi da
        shared = [f for f in open_facts(cid) if f.startswith(f"[{MEM_KIND_LABELS['skin_state']}]")]
        if shared:
            return _json({"has_analysis": False, "khach_tu_chia_se": shared, "phan_tich_da_link": SKIN_PAGE,
                          "goi_y": "Khách chưa phân tích da bằng AI nhưng ĐÃ TỰ CHIA SẺ tình trạng da (`khach_tu_chia_se`): trả "
                                   "lời theo đó trước, nói rõ \"theo bạn từng chia sẻ\"; sau đó nói muốn biết chính xác hơn thì "
                                   + invite[0].lower() + invite[1:]})
        return _json({"has_analysis": False, "phan_tich_da_link": SKIN_PAGE, "goi_y": "Khách chưa phân tích da bằng AI. " + invite})
    profile = rows[0]
    if profile.get("routine"):
        about_routine = ("Routine ở trên là ĐÚNG routine khách đã chọn xây dựng theo kết quả — nêu lại đúng tên sản phẩm, "
                         "không tự thay.")
    else:
        about_routine = ("Khách CHƯA xây dựng routine cho lần này: KHÔNG tự gợi ý sản phẩm; kết thúc bằng câu hỏi khách có muốn "
                         "mình xây dựng routine theo kết quả này không (giao diện có nút Có / Không).")
    return _json({"has_analysis": True, **profile, "report_link": f"{SKIN_PAGE}/report/{profile['analysis_id']}",
                  "luu_y": "Đây là kết quả THAM KHẢO từ ảnh + câu trả lời của khách, không phải chẩn đoán. `photo_notes` là giới "
                           "hạn của ảnh (ít chi tiết / chỉ một góc): nói lại đúng ý cho khách. " + about_routine})

