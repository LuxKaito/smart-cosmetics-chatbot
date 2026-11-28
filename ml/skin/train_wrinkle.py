"""Huấn luyện mô hình KHOANH VÙNG NẾP NHĂN (U-Net, bộ mã hoá ResNet34 đã học ImageNet) trên FFHQ-Wrinkle.

- Vào: ảnh mặt 1024x1024 đã căn kiểu FFHQ + mặt nạ nếp nhăn vẽ tay (`prepare_wrinkle.py`).
- Mỗi vòng: mỗi ảnh train cho MỘT mảnh cắt ngẫu nhiên `--crop` px (xoay ±12°, co giãn 0,75–1,25, lật ngang), rồi làm xấu
  ảnh giống ảnh điện thoại gửi lên API (thu nhỏ rồi phóng lại, nén JPEG, lệch sáng / màu, nhoè nhẹ).
- Đo sau mỗi vòng trên VAL ở cỡ đầy đủ 1024: F1 / JSI theo điểm ảnh (gộp cả tập), ở các ngưỡng 0,3–0,6.
- Giữ trọng số có F1 val cao nhất, cuối cùng xuất ONNX (đã gói sẵn chuẩn hoá màu + sigmoid: vào RGB 0..1, ra xác suất).
- Phòng khi tính nửa độ chính xác (AMP) bị tràn số: mỗi 25 bước giữ một bản sao trọng số còn tốt; gặp loss không hữu hạn thì
  nạp lại bản đó và bỏ qua batch, lặp lại quá `MAX_RESTORES` lần thì dừng. `--resume` để chạy tiếp từ một tệp trọng số.

Chạy (từ thư mục gốc repo):
  ml/skin/.venv/Scripts/python.exe ml/skin/train_wrinkle.py --name wrinkle_unet_r34 --epochs 100
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import time
from pathlib import Path

import cv2
import numpy as np
import segmentation_models_pytorch as smp
import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset

HERE = Path(__file__).parent
DATA = HERE / "data" / "ffhq_wrinkle"
RUNS = HERE / "runs"
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
THRESHOLDS = (0.3, 0.4, 0.5, 0.6)
SNAPSHOT_EVERY, MAX_RESTORES = 25, 20


def read_pair(image_id: str) -> tuple[np.ndarray, np.ndarray]:
    img = cv2.cvtColor(cv2.imread(str(DATA / "images" / f"{image_id}.png")), cv2.COLOR_BGR2RGB)
    mask = cv2.imread(str(DATA / "masks" / "manual_wrinkle_masks" / f"{image_id}.png"), cv2.IMREAD_GRAYSCALE)
    return img, mask


def degrade(img: np.ndarray, rng: random.Random, scale: float | None = None, quality: int | None = None) -> np.ndarray:
    """Thu nhỏ rồi phóng lại + nén JPEG: mặt trong ảnh điện thoại (cạnh dài 1600 px, JPEG 92) nhỏ hơn 1024 px."""
    scale = scale if scale is not None else rng.uniform(0.45, 1.0)
    quality = quality if quality is not None else rng.randint(55, 95)
    h, w = img.shape[:2]
    if scale < 0.999:
        small = cv2.resize(img, (max(int(w * scale), 8), max(int(h * scale), 8)), interpolation=cv2.INTER_AREA)
        img = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(img, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, quality])
    return cv2.cvtColor(cv2.imdecode(buf, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB) if ok else img


def to_tensor(img: np.ndarray) -> torch.Tensor:
    return torch.from_numpy(np.ascontiguousarray(img.transpose(2, 0, 1))).float().div_(255)      # RGB 0..1


class Wrinkles(Dataset):
    def __init__(self, ids: list[str], crop: int = 0, train: bool = False, degraded: bool = False):
        self.ids, self.crop, self.train, self.degraded = ids, crop, train, degraded

    def __len__(self) -> int:
        return len(self.ids)

    def __getitem__(self, k: int):
        img, mask = read_pair(self.ids[k])
        if not self.train:
            if self.degraded:                              # điều kiện "ảnh điện thoại" cố định để so giữa các vòng
                img = degrade(img, random.Random(k), scale=0.6, quality=85)
            return to_tensor(img), torch.from_numpy((mask > 127).astype(np.float32))[None]

        rng = random.Random()
        size, crop = img.shape[0], self.crop
        scale, angle = rng.uniform(0.75, 1.25), rng.uniform(-12, 12)
        half = crop / (2 * scale)
        cx, cy = (rng.uniform(min(half, size / 2), max(size - half, size / 2)) for _ in range(2))
        m = cv2.getRotationMatrix2D((cx, cy), angle, scale)
        m[:, 2] += (crop / 2 - cx, crop / 2 - cy)
        img = cv2.warpAffine(img, m, (crop, crop), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
        mask = cv2.warpAffine(mask, m, (crop, crop), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        if rng.random() < 0.5:
            img, mask = img[:, ::-1], mask[:, ::-1]
        if rng.random() < 0.7:
            img = degrade(np.ascontiguousarray(img), rng)
        if rng.random() < 0.2:
            img = cv2.GaussianBlur(np.ascontiguousarray(img), (0, 0), rng.uniform(0.4, 1.2))
        x = img.astype(np.float32) / 255
        x = x ** rng.uniform(0.8, 1.25)                                                    # gamma
        x = (x - 0.5) * rng.uniform(0.8, 1.2) + 0.5 + rng.uniform(-0.12, 0.12)             # tương phản, độ sáng
        x = x * np.array([rng.uniform(0.94, 1.06) for _ in range(3)], dtype=np.float32)    # cân bằng trắng
        x = np.clip(x, 0, 1).astype(np.float32)
        return (torch.from_numpy(np.ascontiguousarray(x.transpose(2, 0, 1))),
                torch.from_numpy((np.ascontiguousarray(mask) > 127).astype(np.float32))[None])


class Deploy(nn.Module):
    """Bản xuất ONNX: nhận RGB 0..1 (N,3,H,W), trả xác suất nếp nhăn (N,1,H,W)."""
    def __init__(self, net: nn.Module):
        super().__init__()
        self.net = net
        self.register_buffer("mean", torch.tensor(MEAN).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor(STD).view(1, 3, 1, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return torch.sigmoid(self.net((x - self.mean) / self.std))


def loss_fn(logits: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
    bce = nn.functional.binary_cross_entropy_with_logits(logits, target)
    p = torch.sigmoid(logits)
    inter = (p * target).sum((1, 2, 3))
    dice = 1 - (2 * inter + 1) / (p.sum((1, 2, 3)) + target.sum((1, 2, 3)) + 1)
    return bce + dice.mean()


@torch.no_grad()
def evaluate(model: nn.Module, loader: DataLoader, device: str) -> dict:
    model.eval()
    stats = {t: [0, 0, 0] for t in THRESHOLDS}                     # tp, fp, fn gộp cả tập
    for x, y in loader:
        x, y = x.to(device), y.to(device) > 0.5
        with torch.autocast("cuda", enabled=device == "cuda"):
            p = model(x).float()
        for t in THRESHOLDS:
            pred = p > t
            s = stats[t]
            s[0] += int((pred & y).sum())
            s[1] += int((pred & ~y).sum())
            s[2] += int((~pred & y).sum())
    out = {}
    for t, (tp, fp, fn) in stats.items():
        out[t] = {"f1": 2 * tp / max(2 * tp + fp + fn, 1), "jsi": tp / max(tp + fp + fn, 1),
                  "precision": tp / max(tp + fp, 1), "recall": tp / max(tp + fn, 1)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--encoder", default="resnet34")
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--crop", type=int, default=640)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--resume", default="", help="tệp .pt (state_dict của U-Net) để chạy tiếp")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0, help="chỉ dùng N ảnh train / val (chạy thử)")
    args = ap.parse_args()

    torch.manual_seed(42)
    random.seed(42)
    np.random.seed(42)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.backends.cudnn.benchmark = True

    split = json.loads((DATA / "split.json").read_text(encoding="utf-8"))
    ids = {s: sorted(i for i, v in split.items() if v["split"] == s)[: args.limit or None] for s in ("train", "val")}
    train = DataLoader(Wrinkles(ids["train"], args.crop, train=True), batch_size=args.batch, shuffle=True, drop_last=True,
                       num_workers=args.workers, persistent_workers=args.workers > 0, pin_memory=True)
    val = DataLoader(Wrinkles(ids["val"]), batch_size=1, num_workers=min(args.workers, 2), persistent_workers=args.workers > 0)
    val_degraded = DataLoader(Wrinkles(ids["val"], degraded=True), batch_size=1, num_workers=min(args.workers, 2),
                              persistent_workers=args.workers > 0)

    net = smp.Unet(args.encoder, encoder_weights="imagenet", classes=1, decoder_channels=(256, 128, 64, 32, 16))
    if args.resume:
        net.load_state_dict(torch.load(args.resume, map_location="cpu"))
    model = Deploy(net).to(device).to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW([{"params": net.encoder.parameters(), "lr": args.lr / 5},
                             {"params": [p for n, p in net.named_parameters() if not n.startswith("encoder.")], "lr": args.lr}],
                            weight_decay=1e-4)
    steps, warm = args.epochs * len(train), 2 * len(train)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: (s + 1) / warm if s < warm else 0.02 + 0.98 * 0.5 * (1 + math.cos(math.pi * (s - warm) / max(steps - warm, 1))))
    scaler = torch.amp.GradScaler("cuda", enabled=device == "cuda")

    out = RUNS / args.name
    (out / "weights").mkdir(parents=True, exist_ok=True)
    (out / "args.json").write_text(json.dumps(vars(args), indent=1), encoding="utf-8")
    log = (RUNS / f"train_{args.name}.log").open("a", encoding="utf-8")

    def say(text: str) -> None:
        print(text, flush=True)
        log.write(text + "\n")
        log.flush()

    say(f"== {args.name}: U-Net {args.encoder} · {len(ids['train'])} ảnh train · {len(ids['val'])} ảnh val · mảnh cắt {args.crop} px · "
        f"batch {args.batch} · {args.epochs} vòng · {device} {torch.cuda.get_device_name(0) if device == 'cuda' else ''}")
    rows, best, started = [], (-1.0, 0, 0.5), time.perf_counter()
    good = {k: v.detach().clone() for k, v in net.state_dict().items()}     # bản sao trọng số gần nhất còn hữu hạn
    restores = 0
    if args.resume:
        first = evaluate(model, val, device)
        t_first = max(THRESHOLDS, key=lambda t: first[t]["f1"])
        best = (round(first[t_first]["f1"], 4), 0, t_first)
        torch.save(net.state_dict(), out / "weights" / "best.pt")
        say(f"Chạy tiếp từ {args.resume}: val F1 {best[0]:.4f} ở ngưỡng {t_first}")
    for epoch in range(1, args.epochs + 1):
        model.train()
        total, t0 = 0.0, time.perf_counter()
        for k, (x, y) in enumerate(train, 1):
            x = x.to(device, non_blocking=True).to(memory_format=torch.channels_last)
            y = y.to(device, non_blocking=True)
            with torch.autocast("cuda", enabled=device == "cuda"):
                logits = net((x - model.mean) / model.std)
            loss = loss_fn(logits.float(), y)
            if not torch.isfinite(loss):
                restores += 1
                net.load_state_dict(good)                                   # BatchNorm cũng đã dính NaN -> nạp lại cả mô hình
                opt.zero_grad(set_to_none=True)
                sched.step()
                say(f"   !! loss không hữu hạn ở vòng {epoch} bước {k}: nạp lại trọng số còn tốt (lần {restores})")
                if restores > MAX_RESTORES:
                    raise SystemExit("Dừng: loss không hữu hạn lặp lại quá nhiều lần.")
                continue
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            total += loss.item()
            if k % SNAPSHOT_EVERY == 0 and all(torch.isfinite(p).all() for p in net.parameters()):
                good = {name: v.detach().clone() for name, v in net.state_dict().items()}
            if k % 50 == 0:
                say(f"   vòng {epoch} · bước {k}/{len(train)} · loss {total / k:.4f}")
        clean, rough = evaluate(model, val, device), evaluate(model, val_degraded, device)
        t_best = max(THRESHOLDS, key=lambda t: clean[t]["f1"])
        row = {"epoch": epoch, "train_loss": round(total / len(train), 4), "val_f1": round(clean[t_best]["f1"], 4),
               "val_jsi": round(clean[t_best]["jsi"], 4), "val_precision": round(clean[t_best]["precision"], 4),
               "val_recall": round(clean[t_best]["recall"], 4), "threshold": t_best,
               "val_f1_degraded": round(max(r["f1"] for r in rough.values()), 4), "seconds": round(time.perf_counter() - t0)}
        rows.append(row)
        with (out / "results.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            w.writeheader()
            w.writerows(rows)
        mark = ""
        if row["val_f1"] > best[0]:
            best, mark = (row["val_f1"], epoch, t_best), "  <- tốt nhất"
            torch.save(net.state_dict(), out / "weights" / "best.pt")
        mem = f" · GPU {torch.cuda.max_memory_allocated() / 2**30:.1f} GB" if device == "cuda" else ""
        say(f"vòng {epoch:3d}/{args.epochs} · loss {row['train_loss']:.4f} · val F1 {row['val_f1']:.4f} (JSI {row['val_jsi']:.4f}, "
            f"P {row['val_precision']:.3f}, R {row['val_recall']:.3f}, ngưỡng {t_best}) · val ảnh xấu F1 {row['val_f1_degraded']:.4f} · "
            f"{row['seconds']} giây{mem}{mark}")
    torch.save(net.state_dict(), out / "weights" / "last.pt")
    say(f"Xong sau {(time.perf_counter() - started) / 60:.0f} phút. Tốt nhất: vòng {best[1]}, val F1 {best[0]:.4f} ở ngưỡng {best[2]}.")

    net.load_state_dict(torch.load(out / "weights" / "best.pt", map_location="cpu"))
    deploy = Deploy(net).cpu().eval()
    onnx_path = out / "weights" / "best.onnx"
    torch.onnx.export(deploy, torch.zeros(1, 3, 1024, 1024), str(onnx_path), opset_version=17, input_names=["image"],
                      output_names=["prob"], dynamo=False)
    say(f"ONNX: {onnx_path} ({onnx_path.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
