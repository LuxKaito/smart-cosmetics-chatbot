"""Các đoạn nối của luồng soi da mà ảnh tổng hợp (0 khung mụn) không chạm tới: toạ độ khung mụn -> vùng, nhánh chia ô
của model thật, lọc hàng hết ở mọi template gợi ý, nạp lại hồ sơ soi da vào graph, dọn bản nháp bỏ dở."""
import base64
import io
import json
from pathlib import Path

import psycopg
import pytest
from PIL import Image, ImageDraw

from chatbot.core.config import get_settings
from chatbot.knowledge.client import get_graph
from chatbot.knowledge.cypher import personal as P
from chatbot.knowledge.cypher.products import FILTER_PRODUCTS, SIMILAR_PRODUCTS
from chatbot.skin import analysis as A
from chatbot.skin import models as M
from chatbot.skin.regions import face_box, validate_landmarks

XY = validate_landmarks(json.loads((Path(__file__).parents[1] / "fixtures" / "canonical_face_landmarks.json").read_text()))


def _jpeg(size: int) -> bytes:
    img = Image.new("RGB", (size, size), (165, 135, 118))
    d = ImageDraw.Draw(img)
    for i in range(0, size, 12):
        d.line([(i, 0), (i, size)], fill=(120,) * 3)
        d.line([(0, i), (size, i)], fill=(120,) * 3)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return buf.getvalue()


class _FakeDetector:
    """Trả một khung ở giữa trán (điểm 151) và một khung trên môi (điểm 13), theo pixel của ẢNH CẮT mặt."""
    def __init__(self, W, H):
        self.x1, self.y1, _, _ = face_box(XY, W, H)
        self.W, self.H = W, H

    names = ["acne"]

    def detect(self, crop):
        out = []
        for idx in (151, 13):
            cx, cy = XY[idx][0] * self.W - self.x1, XY[idx][1] * self.H - self.y1
            out.append((cx - 8, cy - 8, cx + 8, cy + 8, 0.9, 0))
        return out


def test_detection_coordinates_map_back_to_the_full_image_and_lips_are_dropped(monkeypatch):
    size = 1600
    monkeypatch.setattr(M, "get_detector", lambda: _FakeDetector(size, size))
    result = A.analyze_photos([(_jpeg(size), XY.tolist())])
    assert [d["region"] for d in result["detections"]] == ["forehead"]          # khung trên môi bị loại
    x1, y1, x2, y2 = result["detections"][0]["box"]
    assert abs((x1 + x2) / 2 - XY[151][0]) < 0.003 and abs((y1 + y2) / 2 - XY[151][1]) < 0.003
    assert result["acne_by_region"]["forehead"] == 1 and sum(result["acne_by_region"].values()) == 1


def test_real_model_runs_single_pass_on_a_frame_and_tiles_a_larger_face():
    """Model đi kèm mã nguồn nhận 1280 px: khung hình tối đa 1600 px của frontend chạy MỘT lượt; ảnh rộng hơn thì chia ô."""
    M.get_detector.cache_clear()
    model = M.get_detector()
    assert model.input_size == 1280
    frame = Image.open(io.BytesIO(_jpeg(1600)))
    assert frame.width <= model.input_size * M.TILE_RATIO
    big = frame.resize((2000, 2000))
    assert big.width > model.input_size * M.TILE_RATIO
    for img in (frame, big):
        dets = model.detect(img)
        assert isinstance(dets, list) and all(len(d) == 5 for d in dets)


@pytest.mark.parametrize("cid", ["KH0169", "KH0164", "KH0248", "KH0034"])
def test_every_recommendation_template_returns_only_in_stock_products(cid):
    g = get_graph()
    names = [r["product"] for r in g.query(P.ANCHOR_RECENT, params={"customer_id": cid})]
    checks = {
        "recommend": g.query(P.RECOMMEND_FOR_ME, params={"customer_id": cid, "category": None, "brand": None,
                                                          "max_price": None, "limit": 30}),
        "complementary": g.query(P.COMPLEMENTARY_PRODUCTS, params={"customer_id": cid, "anchors": names, "category": None,
                                                                    "max_price": None, "limit": 30}),
        "filter": g.query(FILTER_PRODUCTS, params={"category": None, "category_group": None, "ingredients": None,
                                                   "skin_type": None, "benefits": None, "only": None, "prefer": None,
                                                   "free_of": None, "brand": None, "origin": None,
                                                   "price_segment": None, "min_price": None, "max_price": None,
                                                   "min_rating": None, "sort_by": "buyers", "limit": 30, "exclude": [], "without": []}),
        "similar": g.query(SIMILAR_PRODUCTS, params={"name": names[0], "limit": 20, "cheaper": False}) if names else [],
    }
    routine = g.query(P.ROUTINE_FOR_ME, params={"customer_id": cid, "skin_type": None, "max_price": None})
    products = [r["product"] for rows in checks.values() for r in rows]
    products += [s["product"] for r in routine for s in r["suggestions"]]
    assert products
    out = g.query("MATCH (p:Product) WHERE p.id IN $names AND p.in_stock = false RETURN p.id AS p", params={"names": products})
    assert out == [], out


def test_resync_graph_restores_final_analyses_and_drafts_are_purged(client):
    from chatbot.skin.store import resync_graph

    token = client.post("/api/v1/auth/dev-login", json={"customer_id": "KH0014"}).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    body = {"photos": [{"image": "data:image/jpeg;base64," + base64.b64encode(_jpeg(700)).decode(), "landmarks": XY.tolist()}]}
    try:
        first = client.post("/api/v1/skin/analyses", json=body, headers=h).json()
        second = client.post("/api/v1/skin/analyses", json=body, headers=h).json()
        first_photo = get_settings().skin_photo_dir / "KH0014" / f"{first['analysis_id']}.jpg"
        assert not first_photo.exists()                                       # bản nháp cũ + ảnh đã bị dọn
        assert client.get(f"/api/v1/skin/analyses/{first['analysis_id']}", headers=h).status_code == 404
        client.post(f"/api/v1/skin/analyses/{second['analysis_id']}/answers", headers=h,
                    json={"answers": {"oil": "none", "tight": "dry", "sensitive": "rarely"}})
        g = get_graph()
        g.query("MATCH (a:SkinAnalysis {id: $id}) DETACH DELETE a", params={"id": second["analysis_id"]})
        assert resync_graph(g, get_settings().postgres_uri) >= 1
        rows = g.query("MATCH (:Customer {id: 'KH0014'})-[:HAS_ANALYSIS]->(a {id: $id})-[:INDICATES]->(s) RETURN s.id AS s",
                       params={"id": second["analysis_id"]})
        assert [r["s"] for r in rows] == ["Da khô/Hỗn hợp khô"]
    finally:
        with psycopg.connect(get_settings().postgres_uri, autocommit=True) as conn:
            ids = [r[0] for r in conn.execute("DELETE FROM skin_analyses WHERE customer_id = 'KH0014' RETURNING analysis_id")]
        get_graph().query("MATCH (a:SkinAnalysis) WHERE a.id IN $ids DETACH DELETE a", params={"ids": ids})
        for f in (get_settings().skin_photo_dir / "KH0014").glob("SA-*.jpg"):
            f.unlink()


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from langgraph.checkpoint.memory import InMemorySaver

    from chatbot.main import create_app

    settings = get_settings().model_copy(update={"warmup": False, "app_env": "dev"})

    app = create_app(settings, checkpointer=InMemorySaver(), features=set(), model=_NoModel())
    with TestClient(app) as c:
        yield c


class _NoModel:
    """Test này không chat — agent chỉ cần một model để dựng."""
    def bind_tools(self, *a, **k):
        return self



def test_real_wrinkle_model_measures_the_three_zones_on_a_frontal_frame():
    """Model nếp nhăn đi kèm mã nguồn chạy được qua đúng đường của API: căn mặt -> khoanh vùng -> mật độ ba vùng."""
    from chatbot.skin import wrinkles as W

    W.get_segmenter.cache_clear()
    img = Image.open(io.BytesIO(_jpeg(1024))).convert("RGB")
    out = W.measure(img, XY)
    assert out is not None and set(out["density"]) == set(W.ZONES)
    assert all(0.0 <= v <= 1.0 for v in out["density"].values())
    result = A.analyze_photos([(_jpeg(1024), XY.tolist())])
    assert set(result["measures"]["wrinkles"]["density"]) == set(W.ZONES) and "redness" in result["measures"]
