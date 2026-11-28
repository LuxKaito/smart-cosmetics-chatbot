"""478 điểm mốc MediaPipe cho 1.000 ảnh FFHQ — dùng ĐÚNG tệp `face_landmarker.task` mà trang web chạy trong trình duyệt.

Có điểm mốc thật thì chạy được toàn bộ đường xử lý của API (`analyze_image`) trên mặt người thật, thay vì chỉ trên ảnh tổng hợp.
Môi trường riêng (mediapipe chưa có bản cho Python 3.13):
  uv venv ml/skin/.venv-mp --python 3.12 && uv pip install --python ml/skin/.venv-mp/Scripts/python.exe mediapipe
Chạy:  ml/skin/.venv-mp/Scripts/python.exe ml/skin/landmarks_ffhq.py
"""
from __future__ import annotations

import json
from pathlib import Path

import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

HERE = Path(__file__).parent
DATA = HERE / "data" / "ffhq_wrinkle"
MODEL = HERE.parents[1] / "frontend" / "public" / "models" / "face_landmarker.task"


def main() -> None:
    options = vision.FaceLandmarkerOptions(base_options=mp_python.BaseOptions(model_asset_buffer=MODEL.read_bytes()), num_faces=1)
    out, missing = {}, []
    with vision.FaceLandmarker.create_from_options(options) as landmarker:
        for k, path in enumerate(sorted((DATA / "images").glob("*.png")), 1):
            faces = landmarker.detect(mp.Image.create_from_file(str(path))).face_landmarks
            if faces:
                out[path.stem] = [[round(p.x, 5), round(p.y, 5), round(p.z, 5)] for p in faces[0]]
            else:
                missing.append(path.stem)
            if k % 200 == 0:
                print(f"  {k} ảnh", flush=True)
    (DATA / "landmarks478.json").write_text(json.dumps(out), encoding="utf-8")
    print(f"{len(out)} ảnh có điểm mốc, {len(missing)} ảnh không tìm thấy mặt: {missing[:10]}")


if __name__ == "__main__":
    main()
