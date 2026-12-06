"""Huấn luyện mô hình phát hiện từng loại tổn thương mụn (7 lớp, tập của `prepare_acne_types.py`) rồi xuất ONNX cho API.

Cấu hình nhắm tới đường chạy thật: khung hình tối đa 1600 px -> mô hình nhận 1280 px, MỘT lượt cho mỗi khung hình
(AcneDetector chỉ chia ô khi ảnh rộng hơn cạnh đầu vào x 1,4). Nốt mụn chỉ khoảng 20 px ở cỡ này nên giữ ảnh vào lớn và
giảm các phép biến đổi màu (màu đỏ của nốt là tín hiệu chính).

Chạy (từ thư mục gốc repo; ultralytics chỉ cần lúc huấn luyện nên không nằm trong dependency của chatbot ở pyproject.toml):
  ml/skin/.venv/Scripts/python.exe ml/skin/train_acne.py --model yolo11n.pt --batch 4 --name acne_types_y11n_1280
  ml/skin/.venv/Scripts/python.exe ml/skin/train_acne.py --name acne_types_y11n_1280 --resume --batch 2   # chạy tiếp
Bản 2 (học tiếp từ bản đang dùng trên AcneSCU + ACNE04, xem `prepare_acne04_types.py`):
  ml/skin/.venv/Scripts/python.exe ml/skin/train_acne.py --model ml/skin/runs/acne_types_y11n_1280/weights/best.pt \n      --data ml/skin/data/acne_mix/acne_mix.yaml --name acne_mix_y11n_1280 --epochs 60 --patience 15 --lr0 0.002 --batch 4
Ultralytics (AGPL-3.0) và trọng số khởi đầu huấn luyện sẵn trên COCO được tải khi chạy lần đầu.
"""
from __future__ import annotations

import argparse
from pathlib import Path

HERE = Path(__file__).parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="yolo11n.pt")
    ap.add_argument("--name", default="acne_types_y11n_1280")
    ap.add_argument("--imgsz", type=int, default=1280)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--patience", type=int, default=25)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--max-det", type=int, default=500, help="có ảnh hơn 400 nốt: mặc định 300 sẽ cắt bớt khi đo")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--lr0", type=float, default=None, help="đặt thì dùng SGD với lr0 này (optimizer=auto bỏ qua lr0)")
    ap.add_argument("--data", default=str(HERE / "data" / "acne_types" / "acne_types.yaml"))
    args = ap.parse_args()

    from ultralytics import YOLO

    run_dir = HERE / "runs" / args.name
    if args.resume:
        model = YOLO(str(run_dir / "weights" / "last.pt"))
        # Chạy tiếp được với batch / số luồng khác (ví dụ giảm tải khi GPU laptop bị treo vì nóng).
        model.train(resume=True, batch=args.batch, workers=args.workers)
    else:
        model = YOLO(args.model)
        model.train(
            data=args.data, project=str(HERE / "runs"), name=args.name, exist_ok=True,
            imgsz=args.imgsz, batch=args.batch, epochs=args.epochs, patience=args.patience, workers=args.workers,
            device=0, amp=True, seed=42, deterministic=True, cos_lr=True, max_det=args.max_det,
            hsv_h=0.005, hsv_s=0.3, hsv_v=0.3,           # đổi màu nhẹ: giữ sắc đỏ của nốt mụn
            degrees=10, translate=0.1, scale=0.3, fliplr=0.5, flipud=0.0,
            mosaic=0.5, close_mosaic=15, mixup=0.0,
            plots=True, save_period=-1, verbose=False,
            **({"optimizer": "SGD", "lr0": args.lr0, "warmup_epochs": 1} if args.lr0 else {}))
    best = run_dir / "weights" / "best.pt"
    onnx = YOLO(str(best)).export(format="onnx", imgsz=args.imgsz, opset=17, simplify=True, dynamic=False)
    print(f"ONNX: {onnx}")


if __name__ == "__main__":
    main()
