/** Wording for what the assistant is doing, in the shopper's words (not the tool's name). */
const TOOL_LABELS: Record<string, string> = {
  find_consultation_slots: "Tìm giờ trống",
  list_my_consultations: "Xem lịch hẹn của bạn",
  book_consultation: "Đặt lịch",
  reschedule_my_consultation: "Đổi lịch",
  cancel_my_consultation: "Huỷ lịch",
  recommend_for_me: "Chọn món hợp với bạn",
  build_my_routine: "Xếp các bước chăm da",
  get_my_orders: "Xem đơn hàng",
  get_my_order_detail: "Xem chi tiết đơn",
  get_my_purchases: "Xem món bạn đã mua",
  get_my_profile: "Xem hồ sơ của bạn",
  get_my_skin_profile: "Xem kết quả phân tích da",
  recall_user_facts: "Nhớ lại sở thích của bạn",
  search_products_semantic: "Tìm theo nhu cầu",
  filter_products: "Lọc sản phẩm",
  get_product_details: "Xem chi tiết sản phẩm",
  find_similar_products: "Tìm món tương tự",
  suggest_complementary_products: "Tìm món dùng kèm",
  resolve_product_entities: "Dò tên sản phẩm",
};

export const toolLabel = (name: string) => TOOL_LABELS[name] ?? name.replaceAll("_", " ");

const PRICE = new Intl.NumberFormat("vi-VN");
const clip = (text: string, max = 46) => (text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text);

/** The part of a tool call a shopper cares about: "Serum, chống nước, dưới 300.000đ". */
export function toolDetail(args: Record<string, unknown>): string {
  const parts: string[] = [];
  const text = (key: string) => {
    const value = args[key];
    if (typeof value === "string" && value.trim()) parts.push(clip(value.trim()));
  };
  ["name", "query", "term", "category", "category_group", "brand", "skin_type", "benefit", "origin", "price_segment"].forEach(text);
  if (Array.isArray(args.ingredients) && args.ingredients.length) parts.push(args.ingredients.join(", "));
  const min = Number(args.min_price) || 0;
  const max = Number(args.max_price) || 0;
  if (min && max) parts.push(`${PRICE.format(min)}–${PRICE.format(max)}đ`);
  else if (max) parts.push(`dưới ${PRICE.format(max)}đ`);
  else if (min) parts.push(`từ ${PRICE.format(min)}đ`);
  if (args.sort_by === "buyers") parts.push("bán chạy");
  if (args.sort_by === "price_asc") parts.push("giá thấp trước");
  return parts.join(", ");
}

const VERDICTS: Record<string, string> = {
  relevant: "phù hợp",
  irrelevant: "chưa phù hợp",
  unclear: "chưa rõ",
  yes: "đạt",
  no: "chưa đạt",
};

export const evaluatorLabel = (kind: "grade" | "critique", verdict: string) =>
  `${kind === "grade" ? "Chấm tài liệu" : "Kiểm tra câu trả lời"}: ${VERDICTS[verdict] ?? verdict}`;

export const STARTERS = [
  "Gợi ý serum cho mình",
  "Da mình hay bong tróc, nên dùng gì?",
  "Đơn gần nhất của mình có gì?",
  "Đặt lịch soi da chiều mai",
];

/** A guest has no orders and cannot book: offer product questions instead. */
export const GUEST_STARTERS = [
  "Kem chống nắng chịu nước để đi biển",
  "Da mình hay bong tróc, nên dùng gì?",
  "Serum nào đang bán chạy?",
  "Sữa rửa mặt dịu nhẹ dưới 200.000đ",
];
