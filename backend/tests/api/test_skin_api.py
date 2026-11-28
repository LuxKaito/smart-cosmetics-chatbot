"""API phân tích da trên ứng dụng thật (PostgreSQL / Neo4j / Redis thật, model ONNX thật) — ảnh tổng hợp + mặt chuẩn MediaPipe.

Chỉ dùng khách KH0012 / KH0013 và các khách vãng lai DO CHÍNH TEST TẠO RA; xoá các lần phân tích của họ trước + sau mỗi test.
Cơ sở dữ liệu này cũng là của ứng dụng đang chạy nên test KHÔNG được đụng tới hồ sơ của khách vãng lai khác.
"""
import base64
import io
import json
from pathlib import Path

import psycopg
import pytest
from PIL import Image, ImageDraw

from chatbot.core.config import get_settings
from chatbot.core.security import identity_from_token
from chatbot.knowledge.client import get_graph

API = "/api/v1"
ME, OTHER = "KH0012", "KH0013"
LANDMARKS = json.loads((Path(__file__).parents[1] / "fixtures" / "canonical_face_landmarks.json").read_text())
GUESTS: list[str] = []          # chủ thể `guest:<id>` của các khách vãng lai do test tạo ra


def _purge():
    with psycopg.connect(get_settings().postgres_uri, autocommit=True) as conn:
        ids = [r[0] for r in conn.execute("DELETE FROM skin_analyses WHERE customer_id = ANY(%s) OR owner = ANY(%s) "
                                          "RETURNING analysis_id", ([ME, OTHER], GUESTS)).fetchall()]
    if ids:
        get_graph().query("MATCH (a:SkinAnalysis) WHERE a.id IN $ids DETACH DELETE a", params={"ids": ids})
    root = get_settings().skin_photo_dir
    for folder in [root / ME, root / OTHER, *(root / g.replace(":", "_") for g in GUESTS)]:
        if folder.exists():
            for f in folder.glob("SA-*.jpg"):
                f.unlink()
            if folder.name.startswith("guest_"):
                folder.rmdir()


def _forget_test_allergies():
    get_graph().query("MATCH (n) WHERE (n:Episode OR n:UserFact) AND n.id STARTS WITH 'TEST-SKIN-' DETACH DELETE n")


def _remember_allergy(customer_id: str, text: str, ingredient: str | None = None, key: str = "A"):
    """Một ghi nhớ dị ứng như trợ lý vẫn ghi sau cuộc trò chuyện (mã bắt đầu bằng TEST-SKIN- để dọn được)."""
    g = get_graph()
    g.query("MATCH (c:Customer {id: $c}) "
            "CREATE (c)-[:HAS_EPISODE]->(e:Episode {id: $eid, at: datetime(), user_text: $t})-[:MENTIONS]->"
            "(:UserFact {id: $fid, kind: 'allergy', topic: 'test', text: $t, confidence: 1.0, valid_from: datetime(), "
            "recorded_at: datetime()})", params={"c": customer_id, "eid": f"TEST-SKIN-EP-{key}", "fid": f"TEST-SKIN-FACT-{key}", "t": text})
    if ingredient:
        g.query("MATCH (f:UserFact {id: $fid}), (i:Ingredient {id: $i}) MERGE (f)-[:ABOUT]->(i)",
                params={"fid": f"TEST-SKIN-FACT-{key}", "i": ingredient})


@pytest.fixture(autouse=True)
def clean_skin():
    _purge()
    _forget_test_allergies()
    yield
    _purge()
    _forget_test_allergies()


def login(client, customer_id):
    token = client.post(f"{API}/auth/dev-login", json={"customer_id": customer_id}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def guest_login(client) -> tuple[str, dict]:
    token = client.post(f"{API}/auth/dev-login", json={"customer_id": None}).json()["access_token"]
    GUESTS.append(identity_from_token(token)[0])
    return token, {"Authorization": f"Bearer {token}"}


def _image(brightness=160, size=640) -> str:
    img = Image.new("RGB", (size, size), (brightness, int(brightness * 0.82), int(brightness * 0.72)))
    d = ImageDraw.Draw(img)
    for i in range(0, size, 10):
        d.line([(i, 0), (i, size)], fill=(brightness - 45,) * 3)
        d.line([(0, i), (size, i)], fill=(brightness - 45,) * 3)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _body(image=None, sides=(), source="upload"):
    """Một ảnh thẳng (có điểm mốc) + các ảnh nghiêng `sides` ({"image", "landmarks"})."""
    return {"photos": [{"image": image or _image(), "landmarks": LANDMARKS}, *sides], "source": source}


def _blue(size=640) -> str:
    """Ảnh không có da người (ví dụ ảnh bao bì sản phẩm)."""
    buf = io.BytesIO()
    Image.new("RGB", (size, size), (40, 90, 200)).save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def test_full_flow_draft_answers_report_journey_and_delete(client):
    h = login(client, ME)
    draft = client.post(f"{API}/skin/analyses", json=_body(), headers=h)
    assert draft.status_code == 200, draft.text
    d = draft.json()
    assert d["status"] == "draft" and set(d["regions"]) == {"forehead", "nose", "right_cheek", "left_cheek", "chin"}
    assert "sensitive" in d["questions"] and d["question_items"][0]["options"]
    assert d["has_photo"] is True and d["photos"] == ["front"] and d["outline"] and d["in_account"] is True

    early = client.post(f"{API}/skin/analyses/{d['analysis_id']}/routine", json={}, headers=h)
    assert early.status_code == 409 and early.json()["code"] == "NOT_FINAL"         # chưa trả lời câu hỏi thì chưa dựng routine
    final = client.post(f"{API}/skin/analyses/{d['analysis_id']}/answers", headers=h,
                        json={"answers": {"oil": "oily", "tight": "normal", "sensitive": "often"}})
    assert final.status_code == 200, final.text
    f = final.json()
    assert f["status"] == "final" and f["result"]["skin_types"][0] == "Da dầu/Hỗn hợp dầu"
    assert "Da nhạy cảm" in f["result"]["skin_types"] and f["result"]["summary"]
    assert f["routine"] is None                                                       # routine chỉ dựng khi khách bấm
    # không chọn lưu ảnh: ảnh và viền mặt bị xoá ngay khi có kết quả, các góc đã chụp vẫn được ghi lại
    assert f["has_photo"] is False and f["outline"] is None and f["photos"] == ["front"]
    assert client.get(f"{API}/skin/analyses/{d['analysis_id']}/photo", headers=h).status_code == 404
    assert not (get_settings().skin_photo_dir / ME / f"{d['analysis_id']}.jpg").exists()
    assert f["result"]["capture"]["views"] == 1 and f["result"]["capture"]["detail"] in ("ok", "low")
    other = client.post(f"{API}/skin/analyses/{d['analysis_id']}/routine", json={}, headers=login(client, OTHER))
    assert other.status_code == 404                                                   # không dựng routine cho lần của người khác
    built = client.post(f"{API}/skin/analyses/{d['analysis_id']}/routine", json={"max_price": 400000}, headers=h)
    assert built.status_code == 200, built.text
    f = built.json()
    products = [s["primary"] for part in ("am", "pm") for s in f["routine"][part]]
    assert products and all(p["sale_price"] <= 400000 for p in products) and all("image_url" in p for p in products)

    journey = client.get(f"{API}/skin/analyses", headers=h).json()
    assert [a["analysis_id"] for a in journey["analyses"]] == [d["analysis_id"]]
    assert journey["analyses"][0]["has_photo"] is False and journey["last_outline"] is None
    graph = get_graph().query("MATCH (:Customer {id:$c})-[:HAS_ANALYSIS]->(a)-[:INDICATES]->(s) RETURN a.routine AS r, "
                              "collect(s.id) AS s", params={"c": ME})
    assert graph and "Da nhạy cảm" in graph[0]["s"] and graph[0]["r"]   # agent đọc được hồ sơ + đúng routine đã lưu

    assert client.get(f"{API}/skin/analyses/{d['analysis_id']}", headers=login(client, OTHER)).status_code == 404
    assert client.delete(f"{API}/skin/analyses/{d['analysis_id']}", headers=h).status_code == 204
    assert client.get(f"{API}/skin/analyses", headers=h).json()["analyses"] == []


def test_photo_is_kept_only_with_consent_without_exif_and_removed_with_the_analysis(client):
    h = login(client, ME)
    d = client.post(f"{API}/skin/analyses", json=_body(), headers=h).json()
    stored = get_settings().skin_photo_dir / ME / f"{d['analysis_id']}.jpg"
    assert d["has_photo"] is True and stored.exists()                              # bản nháp giữ ảnh tạm
    kept = client.post(f"{API}/skin/analyses/{d['analysis_id']}/answers", headers=h, json={**OILY_ANSWERS, "keep_photos": True}).json()
    assert kept["has_photo"] is True and kept["outline"] and stored.exists()
    assert client.get(f"{API}/skin/analyses", headers=h).json()["analyses"][0]["has_photo"] is True
    r = client.get(f"{API}/skin/analyses/{d['analysis_id']}/photo", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert not Image.open(io.BytesIO(r.content)).getexif()
    assert client.get(f"{API}/skin/analyses/{d['analysis_id']}/photo?pose=left", headers=h).status_code == 404   # chỉ có chính diện
    assert client.get(f"{API}/skin/analyses/{d['analysis_id']}/photo?pose=../x", headers=h).status_code == 422
    assert client.get(f"{API}/skin/analyses/{d['analysis_id']}/photo", headers=login(client, OTHER)).status_code == 404
    assert client.delete(f"{API}/skin/analyses/{d['analysis_id']}", headers=h).status_code == 204
    assert not stored.exists() and not stored.parent.exists()                       # thư mục rỗng cũng được dọn


def test_guest_analyses_then_logs_in_and_the_result_moves_into_the_account(client):
    token, g = guest_login(client)
    d = client.post(f"{API}/skin/analyses", json=_body(), headers=g)
    assert d.status_code == 200, d.text
    aid = d.json()["analysis_id"]
    assert d.json()["in_account"] is False
    final = client.post(f"{API}/skin/analyses/{aid}/answers", headers=g,
                        json={"answers": {"oil": "oily", "tight": "normal", "sensitive": "rarely"}, "keep_photos": True})
    assert final.status_code == 200 and final.json()["routine"] is None
    built = client.post(f"{API}/skin/analyses/{aid}/routine", json={}, headers=g)
    assert built.status_code == 200 and built.json()["routine"]["am"]              # khách vãng lai vẫn dựng được routine
    assert [a["analysis_id"] for a in client.get(f"{API}/skin/analyses", headers=g).json()["analyses"]] == [aid]
    assert client.get(f"{API}/skin/analyses/{aid}/photo", headers=g).status_code == 200
    assert get_graph().query("MATCH (a:SkinAnalysis {id: $id}) RETURN a", params={"id": aid}) == []   # chưa vào đồ thị
    _, other_guest = guest_login(client)
    assert client.get(f"{API}/skin/analyses/{aid}", headers=other_guest).status_code == 404          # khách vãng lai khác không thấy

    h = login(client, ME)
    assert client.get(f"{API}/skin/analyses/{aid}", headers=h).status_code == 404                      # chưa nhận thì chưa có
    assert client.post(f"{API}/skin/analyses/claim", json={"guest_token": token}, headers=g).status_code == 401
    assert client.post(f"{API}/skin/analyses/claim", json={"guest_token": "x.y.z"}, headers=h).status_code == 422
    me_token = h["Authorization"].split()[1]
    assert client.post(f"{API}/skin/analyses/claim", json={"guest_token": me_token}, headers=h).status_code == 422
    claimed = client.post(f"{API}/skin/analyses/claim", json={"guest_token": token}, headers=h)
    assert claimed.status_code == 200 and claimed.json() == {"claimed": 1}
    mine = client.get(f"{API}/skin/analyses/{aid}", headers=h).json()
    assert mine["in_account"] is True and mine["status"] == "final"
    assert client.get(f"{API}/skin/analyses/{aid}/photo", headers=h).status_code == 200
    assert (get_settings().skin_photo_dir / ME / f"{aid}.jpg").exists()
    assert client.get(f"{API}/skin/analyses", headers=g).json()["analyses"] == []                     # không còn ở phía khách vãng lai
    graph = get_graph().query("MATCH (:Customer {id:$c})-[:HAS_ANALYSIS]->(a {id:$id}) RETURN a.routine AS r",
                              params={"c": ME, "id": aid})
    assert graph and graph[0]["r"]                                                                   # chatbot đọc được sau khi nhận
    assert client.post(f"{API}/skin/analyses/claim", json={"guest_token": token}, headers=h).json() == {"claimed": 0}


def test_unclaimed_guest_analyses_expire(client):
    _, g = guest_login(client)
    aid = client.post(f"{API}/skin/analyses", json=_body(), headers=g).json()["analysis_id"]
    folder = get_settings().skin_photo_dir / GUESTS[-1].replace(":", "_")
    assert (folder / f"{aid}.jpg").exists()
    with psycopg.connect(get_settings().postgres_uri, autocommit=True) as conn:
        conn.execute("UPDATE skin_analyses SET created_at = now() - interval '25 hours' WHERE analysis_id = %s", (aid,))
    client.post(f"{API}/skin/analyses", json=_body(), headers=login(client, ME))                      # lần phân tích mới dọn hồ sơ quá hạn
    assert client.get(f"{API}/skin/analyses/{aid}", headers=g).status_code == 404
    assert not folder.exists()


def test_an_abandoned_draft_expires_with_its_temporary_photo(client):
    h = login(client, ME)
    aid = client.post(f"{API}/skin/analyses", json=_body(), headers=h).json()["analysis_id"]
    stored = get_settings().skin_photo_dir / ME / f"{aid}.jpg"
    assert stored.exists()
    with psycopg.connect(get_settings().postgres_uri, autocommit=True) as conn:
        conn.execute("UPDATE skin_analyses SET created_at = now() - interval '25 hours' WHERE analysis_id = %s", (aid,))
    client.post(f"{API}/skin/analyses", json=_body(), headers=login(client, OTHER))                   # lần phân tích mới của người khác
    assert client.get(f"{API}/skin/analyses/{aid}", headers=h).status_code == 404 and not stored.exists()


def _turned(flip: bool) -> list[list[float]]:
    """Mặt chuẩn bị ép một bên quanh chóp mũi — mô phỏng khung hình quay đầu của lần quét ba góc."""
    cx = LANDMARKS[1][0]
    near, far = (0.45, 1.15) if flip else (1.15, 0.45)
    return [[min(max(cx + (p[0] - cx) * (far if p[0] < cx else near), 0.01), 0.99), *p[1:]] for p in LANDMARKS]


def test_three_angle_scan_keeps_three_photos_and_reports_side_views(client):
    h = login(client, ME)
    sides = [{"image": _image(), "landmarks": _turned(False)}, {"image": _image(), "landmarks": _turned(True)}]
    r = client.post(f"{API}/skin/analyses", json=_body(source="scan", sides=sides), headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["source"] == "scan" and d["photos"] == ["front", "right", "left"]   # đúng thứ tự gửi
    assert set(d["measures"]["sides"]) == {"left", "right"} and set(d["measures"]["acne_frames"]["totals"]) == {"front", "left", "right"}
    for pose in ("front", "left", "right"):
        assert client.get(f"{API}/skin/analyses/{d['analysis_id']}/photo?pose={pose}", headers=h).status_code == 200
    final = client.post(f"{API}/skin/analyses/{d['analysis_id']}/answers", headers=h, json={"answers": {}})
    assert final.status_code == 200 and final.json()["status"] == "final"
    assert final.json()["photos"] == ["front", "right", "left"] and final.json()["has_photo"] is False
    assert not list((get_settings().skin_photo_dir / ME).glob(f"{d['analysis_id']}*"))                # cả ba ảnh đã bị xoá
    assert client.delete(f"{API}/skin/analyses/{d['analysis_id']}", headers=h).status_code == 204

    two_fronts = [{"image": _image(), "landmarks": LANDMARKS}]
    d = client.post(f"{API}/skin/analyses", json=_body(sides=two_fronts), headers=h).json()
    assert d["photos"] == ["front", "close-1"]                       # trùng góc: ảnh sau phân tích như ảnh cận da
    assert client.delete(f"{API}/skin/analyses/{d['analysis_id']}", headers=h).status_code == 204
    too_many = [sides[0], sides[1], {"image": _image(), "landmarks": None}]
    assert client.post(f"{API}/skin/analyses", json=_body(sides=too_many), headers=h).status_code == 422   # tối đa 3 ảnh


def test_a_close_up_skin_photo_without_a_whole_face_is_analysed(client):
    h = login(client, ME)
    r = client.post(f"{API}/skin/analyses", json={"photos": [{"image": _image(), "landmarks": None}]}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["photos"] == ["close-1"] and d["regions"] == {} and len(d["measures"]["closeups"]) == 1
    assert d["acne_overview"]["closeups"] == [d["measures"]["closeups"][0]["count"]]
    assert client.get(f"{API}/skin/analyses/{d['analysis_id']}/photo?pose=close-1", headers=h).status_code == 200
    final = client.post(f"{API}/skin/analyses/{d['analysis_id']}/answers", headers=h, json=OILY_ANSWERS).json()
    assert final["result"]["capture"]["photos"] == ["close-1"]
    assert any("Chưa có ảnh nhìn thẳng" in n for n in final["result"]["capture"]["notes"])
    assert client.delete(f"{API}/skin/analyses/{d['analysis_id']}", headers=h).status_code == 204


def test_a_photo_without_skin_is_refused_and_nothing_is_stored(client):
    h = login(client, ME)
    before = set((get_settings().skin_photo_dir / ME).glob("*")) if (get_settings().skin_photo_dir / ME).exists() else set()
    r = client.post(f"{API}/skin/analyses", json={"photos": [{"image": _blue(), "landmarks": None}]}, headers=h)
    assert r.status_code == 422 and r.json()["code"] == "QUALITY_NOT_SKIN" and "da mặt" in r.json()["message"]
    after = set((get_settings().skin_photo_dir / ME).glob("*")) if (get_settings().skin_photo_dir / ME).exists() else set()
    assert after == before
    mixed = {"photos": [{"image": _image(), "landmarks": LANDMARKS}, {"image": _blue(), "landmarks": None}]}
    r = client.post(f"{API}/skin/analyses", json=mixed, headers=h)
    assert r.status_code == 422 and r.json()["code"] == "QUALITY_NOT_SKIN" and r.json()["photo"] == 1   # đúng ảnh cần đổi


def test_an_unsafe_photo_stops_the_whole_analysis_and_nothing_is_stored(client, monkeypatch):
    from chatbot.skin import safety

    class Flagged:
        def nsfw_probability(self, img):
            return 0.97

    monkeypatch.setattr(safety, "get_classifier", lambda: Flagged())
    h = login(client, ME)
    folder = get_settings().skin_photo_dir / ME
    before = set(folder.glob("*")) if folder.exists() else set()
    body = {"photos": [{"image": _image(), "landmarks": LANDMARKS}, {"image": _image(), "landmarks": None}]}
    r = client.post(f"{API}/skin/analyses", json=body, headers=h)
    assert r.status_code == 422 and r.json()["code"] == "UNSAFE_IMAGE" and r.json()["photo"] == 0
    assert "không phù hợp" in r.json()["message"]
    assert (set(folder.glob("*")) if folder.exists() else set()) == before


def test_the_bundled_safety_model_does_not_block_an_ordinary_skin_photo():
    from chatbot.skin.safety import BLOCK_FROM, get_classifier

    img = Image.open(io.BytesIO(base64.b64decode(_image().split(",", 1)[1])))
    assert get_classifier().nsfw_probability(img) < BLOCK_FROM


def test_photos_keep_the_order_they_were_sent_in(client):
    h = login(client, ME)
    body = {"photos": [{"image": _image(), "landmarks": None}, {"image": _image(), "landmarks": LANDMARKS}]}
    d = client.post(f"{API}/skin/analyses", json=body, headers=h).json()
    assert d["photos"] == ["close-1", "front"] and d["detections"] is not None
    assert client.delete(f"{API}/skin/analyses/{d['analysis_id']}", headers=h).status_code == 204


def test_a_dark_photo_is_still_analysed_with_an_honest_note(client):
    h = login(client, ME)
    d = client.post(f"{API}/skin/analyses", json=_body(image=_image(brightness=30)), headers=h).json()
    assert d["measures"]["photo_issues"]["front"] == ["too_dark"]
    final = client.post(f"{API}/skin/analyses/{d['analysis_id']}/answers", headers=h, json=OILY_ANSWERS).json()
    assert final["result"]["capture"]["notes"][0] == "Ảnh hơi tối nên AI có thể bỏ sót một số dấu hiệu."
    assert client.delete(f"{API}/skin/analyses/{d['analysis_id']}", headers=h).status_code == 204


def test_bad_inputs_get_vietnamese_reasons(client):
    h = login(client, ME)
    bad = client.post(f"{API}/skin/analyses", json=_body(image="data:image/jpeg;base64,AAAA"), headers=h)
    assert bad.status_code == 422 and bad.json()["code"] == "BAD_IMAGE"
    assert client.post(f"{API}/skin/analyses", json=_body()).status_code == 401                     # không có token nào


OILY_ANSWERS = {"answers": {"oil": "oily", "tight": "oily", "sensitive": "rarely"}}


def _routine_products(routine):
    return [p for part in ("am", "pm", "weekly") for s in routine[part] for p in (s["primary"], s["alternative"]) if p]


def _finish(client, headers):
    """Phân tích -> trả lời câu hỏi -> bấm "Xây dựng routine"."""
    d = client.post(f"{API}/skin/analyses", json=_body(), headers=headers).json()
    client.post(f"{API}/skin/analyses/{d['analysis_id']}/answers", json=OILY_ANSWERS, headers=headers)
    return client.post(f"{API}/skin/analyses/{d['analysis_id']}/routine", json={}, headers=headers).json()


def test_routine_skips_what_the_customer_told_the_assistant_they_are_allergic_to(client):
    plain = _finish(client, login(client, OTHER))["routine"]
    assert plain["avoided"] == [] and any("Niacinamide" in (p["ingredients"] or []) for p in _routine_products(plain))

    _remember_allergy(ME, "mình bị dị ứng niacinamide", ingredient="Niacinamide")
    routine = _finish(client, login(client, ME))["routine"]
    products = _routine_products(routine)
    assert routine["avoided"] == ["Niacinamide"] and products
    for p in products:                                         # cả sản phẩm chính lẫn lựa chọn khác
        assert p["ingredients"], p["product"]                  # chỉ sản phẩm ĐÃ BIẾT bảng thành phần
        assert "Niacinamide" not in p["ingredients"], p["product"]
    assert "Niacinamide" in routine["notes"][0] and "dị ứng" in routine["notes"][0]


def test_an_allergy_that_cannot_be_mapped_to_an_ingredient_is_reported_not_silently_ignored(client):
    _remember_allergy(ME, "mình hay bị ngứa với kem có mùi thơm nồng", key="B")
    routine = _finish(client, login(client, ME))["routine"]
    assert routine["avoided"] == []
    assert any("Chưa lọc được" in n and "mùi thơm nồng" in n for n in routine["notes"])


def test_claiming_a_guest_result_rebuilds_the_routine_with_the_account_allergies(client):
    token, g = guest_login(client)
    final = _finish(client, g)
    aid = final["analysis_id"]
    assert any("Niacinamide" in (p["ingredients"] or []) for p in _routine_products(final["routine"]))   # khách vãng lai: chưa có ghi nhớ
    _remember_allergy(ME, "mình bị dị ứng niacinamide", ingredient="Niacinamide")
    h = login(client, ME)
    assert client.post(f"{API}/skin/analyses/claim", json={"guest_token": token}, headers=h).json() == {"claimed": 1}
    mine = client.get(f"{API}/skin/analyses/{aid}", headers=h).json()["routine"]
    assert mine["avoided"] == ["Niacinamide"]
    assert all("Niacinamide" not in (p["ingredients"] or []) for p in _routine_products(mine))
    graph = get_graph().query("MATCH (a:SkinAnalysis {id: $id}) RETURN a.routine AS r, a.notes AS n", params={"id": aid})[0]
    first = mine["am"][0]["primary"]["product"]
    assert any(first in line for line in graph["r"]) and any("Niacinamide" in n for n in graph["n"])   # chatbot đọc routine MỚI


def test_progress_needs_two_comparable_analyses_and_is_not_mistaken_for_an_analysis_id(client):
    h = login(client, ME)
    assert client.get(f"{API}/skin/analyses/progress", headers=h).json() == {"text": None, "source": None}
    _finish(client, h)
    assert client.get(f"{API}/skin/analyses/progress", headers=h).json()["text"] is None      # mới một lần
    _finish(client, h)
    r = client.get(f"{API}/skin/analyses/progress", headers=h)
    assert r.status_code == 200 and r.json()["source"] == "template"                             # test không gọi Gemini
    assert "dấu hiệu mụn" in r.json()["text"] and "vẫn ở mức không thấy rõ" in r.json()["text"]
    assert client.get(f"{API}/skin/analyses/progress", headers=h).json() == r.json()             # lần sau đọc từ bộ đệm
    assert client.get(f"{API}/skin/analyses/progress", headers=login(client, OTHER)).json()["text"] is None
    assert client.get(f"{API}/skin/analyses/progress").status_code == 401
