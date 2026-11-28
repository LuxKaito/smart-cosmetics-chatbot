"""Model embedding tiếng Việt AITeamVN/Vietnamese_Embedding_v2 (bge-m3, 1024 chiều, 2048 token) — chạy cục bộ."""
import logging

from chatbot.core.config import get_settings

log = logging.getLogger(__name__)

EMBEDDING_MAX_SEQ_LEN = 2048


def load_embeddings(show_progress: bool = False):
    """Nạp model (vài giây trên GPU). Gọi qua `chatbot.knowledge.client.get_embeddings()` để chỉ nạp một lần."""
    import torch
    from huggingface_hub import snapshot_download
    from langchain_huggingface import HuggingFaceEmbeddings

    settings = get_settings()
    # Model đã đủ trong cache -> nạp thẳng từ thư mục đó, thư viện không hỏi HF Hub lần nào.
    # (Đặt HF_HUB_OFFLINE ở đây vô tác dụng: huggingface_hub đọc biến này ngay lúc import.)
    # Mạng tới Hugging Face chập chờn vẫn ném ConnectError (WinError 10054) dù file đã có sẵn.
    try:
        model_path = snapshot_download(settings.hf_embedding_model, local_files_only=True)
    except Exception:
        model_path = settings.hf_embedding_model
        log.info(f"Chưa có {settings.hf_embedding_model} trong cache — lần đầu tải ~2,3 GB, cần mạng ổn định")

    device = settings.embedding_device
    if device in ("", "auto"):       # auto = có GPU thì dùng GPU, không thì CPU
        device = "cuda" if torch.cuda.is_available() else "cpu"
    elif device.startswith("cuda") and not torch.cuda.is_available():
        log.warning("EMBEDDING_DEVICE=cuda nhưng torch không thấy GPU -> chuyển sang CPU")
        device = "cpu"

    # KHÔNG dùng float16: model XLM-R này tràn số ở fp16 -> vector toàn NaN, Neo4j từ chối ghi
    # ("Vector must only contain finite values"). bfloat16 cùng dải số với fp32 mà chỉ tốn nửa VRAM.
    use_bf16 = device.startswith("cuda") and settings.embedding_fp16 and torch.cuda.is_bf16_supported()
    model_kwargs = {"device": device}
    if use_bf16:
        model_kwargs["model_kwargs"] = {"torch_dtype": torch.bfloat16}

    embeddings = HuggingFaceEmbeddings(
        model_name=model_path,
        model_kwargs=model_kwargs,
        # model dùng dot-product -> chuẩn hoá vector để dot == cosine, khớp COSINE của Neo4j vector index
        encode_kwargs={"normalize_embeddings": True, "batch_size": settings.embedding_batch_size},
        show_progress=show_progress,
    )

    # Tự đặt max_seq_length: mặc định của SentenceTransformer thấp hơn model card -> mô tả dài bị cắt âm thầm.
    # Thuộc tính nội bộ đổi tên giữa các bản langchain-huggingface nên phải dò cả hai.
    if (st := getattr(embeddings, "_client", None) or getattr(embeddings, "client", None)) is not None:
        st.max_seq_length = EMBEDDING_MAX_SEQ_LEN
    return embeddings
