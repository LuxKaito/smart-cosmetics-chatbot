"""Schema structured output của Evaluator."""
from typing import Literal

from pydantic import BaseModel, Field


class RetrievalGrade(BaseModel):
    """Phán quyết về MỘT tập kết quả truy hồi."""
    reasoning: str = Field(description="1-2 câu: khách cần gì, các kết quả đáp ứng tới đâu. Viết TRƯỚC khi chọn verdict.")
    verdict: Literal["relevant", "unclear", "irrelevant"] = Field(
        description="relevant = có ít nhất một kết quả đúng nhu cầu; irrelevant = không kết quả nào đúng loại sản phẩm/nhu cầu; "
                    "unclear = không đủ thông tin để kết luận")
    keep: list[int] = Field(default_factory=list, description="số thứ tự [n] của các kết quả ĐÚNG nhu cầu; rỗng = giữ tất cả")
    rewrite_query: str = Field(default="", description="chỉ khi irrelevant: truy vấn tìm kiếm tốt hơn, GIỮ từ khoá chính của khách "
                                                       "và thêm loại sản phẩm cần tìm, ví dụ 'kem dưỡng ẩm phục hồi cho da khô bong tróc'")


class AnswerCritique(BaseModel):
    """Phán quyết về độ trung thực của câu trả lời so với dữ liệu tool."""
    reasoning: str = Field(description="1-3 câu đối chiếu từng tên sản phẩm / giá / thành phần / công dụng với dữ liệu tool. Viết TRƯỚC.")
    faithful: Literal["yes", "unclear", "no"] = Field(
        description="yes = mọi thông tin về sản phẩm đều có trong dữ liệu tool; no = có thông tin KHÔNG có trong dữ liệu tool; unclear = không chắc")
    unsupported_claims: list[str] = Field(default_factory=list, description="từng thông tin không có căn cứ, chép ngắn gọn")
    feedback: str = Field(default="", description="chỉ khi no: hướng dẫn sửa cụ thể cho người viết câu trả lời")
