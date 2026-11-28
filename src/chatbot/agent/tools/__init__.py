"""Tool của Advisor. `CUSTOMER_TOOLS` là 12 tool đọc knowledge graph (gồm hồ sơ soi da) và tool thông tin cửa hàng
(giao hàng, voucher, đổi trả, thanh toán); hai nhóm "việc của tôi" (đơn hàng, đặt lịch)
chỉ lộ cho model khi hội thoại cần — xem `chatbot.agent.middleware.scope_tools`."""
from chatbot.agent.tools.booking import BOOKING_TOOLS
from chatbot.agent.tools.memory import recall_user_facts
from chatbot.agent.tools.orders import ORDER_TOOLS
from chatbot.agent.tools.personal import build_my_routine, get_my_profile, get_my_purchases, recommend_for_me, suggest_complementary_products
from chatbot.agent.tools.products import (
    filter_products,
    find_similar_products,
    get_product_details,
    resolve_product_entities,
    search_products_semantic,
)
from chatbot.agent.tools.shop import get_shop_policies
from chatbot.agent.tools.skin import get_my_skin_profile

CUSTOMER_TOOLS = [
    search_products_semantic, resolve_product_entities, filter_products, get_product_details, find_similar_products,
    get_my_profile, get_my_purchases, recommend_for_me, suggest_complementary_products, build_my_routine, recall_user_facts,
    get_my_skin_profile, get_shop_policies,
]

__all__ = ["BOOKING_TOOLS", "CUSTOMER_TOOLS", "ORDER_TOOLS"]
