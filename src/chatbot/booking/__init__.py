"""Đặt lịch tư vấn tại cửa hàng: lịch hẹn là nghiệp vụ của dịch vụ `booking` của cửa hàng (đi qua BFF `/internal/booking/*`).

`shop_client` gọi BFF, `views` đổi kết quả sang dạng agent đọc. Chatbot không còn giữ bảng lịch hẹn, hàng đợi thư hay Google
Calendar. Không biết gì về MCP hay agent: MCP server (`chatbot.mcp_servers.booking.server`) là lớp vỏ gọi vào đây.
"""
