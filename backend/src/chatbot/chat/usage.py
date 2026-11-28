"""Token theo từng model và chi phí của một lượt chat."""

# USD cho 1 triệu token theo giá niêm yết của hãng: (input chưa cache, output, input đã cache). Model không có trong bảng ->
# không biết giá -> cost None. Tên là tên model trong phản hồi (cổng Beeknoee trả về tên của hãng, không kèm tiền tố tuyến).
PRICES_USD_PER_M: dict[str, tuple[float, float, float]] = {
    "gemini-3.5-flash-lite": (0.30, 2.50, 0.03),
    "gemini-3.1-flash-lite": (0.25, 1.50, 0.025),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "deepseek-v4.1-flash-1017": (0.30, 1.20, 0.006),
}


def normalize_model(name: str) -> str:
    return (name or "").removeprefix("models/")


def usage_by_model(raw: dict) -> dict[str, dict]:
    """`get_usage_metadata_callback().usage_metadata` ({model: UsageMetadata}) -> {model: {input_tokens, output_tokens, cached_tokens}}.
    `input_tokens` gồm cả phần đã cache (cách tính của Gemini); `cached_tokens` là phần đã cache trong đó."""
    out: dict[str, dict] = {}
    for model, u in (raw or {}).items():
        entry = out.setdefault(normalize_model(model), {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0})
        entry["input_tokens"] += u.get("input_tokens", 0) or 0
        entry["output_tokens"] += u.get("output_tokens", 0) or 0
        entry["cached_tokens"] += (u.get("input_token_details") or {}).get("cache_read", 0) or 0
    return out


def cost_usd(by_model: dict[str, dict]) -> float | None:
    """Chi phí của một lượt (USD). 0.0 khi không có request model nào (câu do guard trả lời); None nếu có model chưa biết giá."""
    total = 0.0
    for model, u in by_model.items():
        price = PRICES_USD_PER_M.get(model)
        if price is None:
            return None
        p_in, p_out, p_cached = price
        cached = min(u["cached_tokens"], u["input_tokens"])
        total += ((u["input_tokens"] - cached) * p_in + cached * p_cached + u["output_tokens"] * p_out) / 1_000_000
    return round(total, 6)
