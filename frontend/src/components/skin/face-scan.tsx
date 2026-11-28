"use client";

import { useEffect, useRef, useState } from "react";
import { Check, ChevronLeft, ChevronRight, LoaderCircle, X } from "lucide-react";
import { evaluate, ISSUE_TEXT, toCanvas, type Issue } from "@/lib/skin/capture";
import { getCpuVideoLandmarker, getLandmarker, LandmarkerError } from "@/lib/skin/landmarker";
import {
  arcOf, FRONT_MIN_FACE_WIDTH, HOLD_MS, headPose, laplacianVariance, nextPose, poseReached, sideOf, SIDE_MIN_FACE_HEIGHT, SIDE_YAW,
  STEADY_MOVE, tickLit, TICKS,
  toGray, turnProgress, type Pose,
} from "@/lib/skin/scan";
import type { Captured } from "@/lib/skin/capture";

export type ScanShot = Captured & { pose: Pose };
export type ScanResult = { front: Captured; sides: (Captured & { pose: "left" | "right" })[] };

type Phase = "starting" | "live" | "denied" | "unsupported" | "failed";
const POSES: Pose[] = ["front", "left", "right"];
const CHIP: Record<Pose, string> = { front: "Thẳng", left: "Trái", right: "Phải" };
const ZERO: Record<Pose, number> = { front: 0, left: 0, right: 0 };
const NO_FACE_RETRY_MS = 4000;
// Khung bầu dục và vòng vạch, theo đơn vị của viewBox: tâm, bán kính khung, bán kính trong / ngoài của vạch
const VIEW = { w: 260, h: 326, cx: 130, cy: 163, rx: 94, ry: 123 };
const TICK = { x: [VIEW.rx + 18, VIEW.rx + 28], y: [VIEW.ry + 20, VIEW.ry + 32] };

/** Quét khuôn mặt như soi gương: nhìn thẳng, quay trái, quay phải — máy tự lấy ba khung hình, khách không bấm chụp.
 *  Hình hiển thị lật gương; ba khung hình gửi đi KHÔNG lật. */
export function FaceScan({ onComplete, onCancel }: {
  onComplete: (r: ScanResult) => void;
  onCancel?: () => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const [phase, setPhase] = useState<Phase>("starting");
  const [errorCode, setErrorCode] = useState("");
  const [done, setDone] = useState<Pose[]>([]);
  const [progress, setProgress] = useState<Record<Pose, number>>(ZERO);
  const [issue, setIssue] = useState<Issue | "pitch" | "closer" | "too_far" | null>("no_face");
  const [light, setLight] = useState<"ok" | "dark" | "bright">("ok");
  const complete = useRef(onComplete);
  useEffect(() => {
    complete.current = onComplete;
  }, [onComplete]);

  useEffect(() => {
    let stream: MediaStream | null = null;
    let raf = 0;
    let stopped = false;
    let lastRun = 0;
    let lastT = 0;
    let lastNose: { x: number; y: number } | null = null;
    // Khung hình nét nhất trong lần giữ yên hiện tại (đo trên vùng mặt của ảnh thu nhỏ); đủ thời gian thì dùng khung này.
    let best: { pose: Pose; score: number; canvas: HTMLCanvasElement; landmarks: number[][] } | null = null;
    let liveSince = 0;             // lúc bắt đầu đo; quá NO_FACE_RETRY_MS mà chưa từng thấy mặt -> thử lại bằng CPU
    let everSawFace = false;
    let cpuRetry: "no" | "loading" | "done" = "no";
    let detector: Awaited<ReturnType<typeof getLandmarker>> | null = null;
    const shots: ScanShot[] = [];
    const held: Record<Pose, number> = { front: 0, left: 0, right: 0 };
    const small = document.createElement("canvas");

    async function start() {
      if (!navigator.mediaDevices?.getUserMedia) return setPhase("unsupported");
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          // Xin độ phân giải cao nhất máy cho (4K nếu có): nhiều điểm ảnh trên da hơn, ít bị làm mịn hơn khi thu nhỏ.
          video: { facingMode: "user", width: { ideal: 3840 }, height: { ideal: 2160 } },
          audio: false,
        });
      } catch {
        return setPhase("denied");
      }
      const v = video.current;
      if (stopped || !v) return stream.getTracks().forEach((t) => t.stop());
      v.srcObject = stream;
      try {
        await v.play();
        detector = await getLandmarker("VIDEO");
        if (stopped) return;
        setPhase("live");
        raf = requestAnimationFrame(loop);
      } catch (e) {
        setErrorCode(e instanceof LandmarkerError ? e.code : "VIDEO_FAILED");
        setPhase("failed");
      }
    }

    function loop(t: number) {
      const v = video.current;
      if (stopped || !v || !detector) return;
      raf = requestAnimationFrame(loop);
      if (cpuRetry === "loading" || t - lastRun < 66 || v.readyState < 2 || !v.videoWidth) return;
      const dt = lastT ? t - lastT : 0;
      lastRun = lastT = t;
      liveSince ||= t;

      const faces = detector.detectForVideo(v, t).faceLandmarks;
      if (faces.length > 0) everSawFace = true;
      else if (!everSawFace && cpuRetry === "no" && t - liveSince > NO_FACE_RETRY_MS) {
        cpuRetry = "loading";
        getCpuVideoLandmarker()
          .then((cpu) => { detector = cpu; })
          .catch(() => undefined)                       // không tải được bản CPU: dùng tiếp bộ nhận diện hiện có, khách vẫn có nút chụp ảnh thay thế
          .finally(() => { cpuRetry = "done"; lastT = 0; });
        return;
      }
      small.width = 240;
      small.height = Math.round((240 * v.videoHeight) / v.videoWidth);
      small.getContext("2d", { willReadFrequently: true })!.drawImage(v, 0, 0, small.width, small.height);
      const check = evaluate(faces, small);
      setLight(check.issues.includes("too_dark") ? "dark" : check.issues.includes("too_bright") ? "bright" : "ok");

      const want = nextPose(shots.map((s) => s.pose));
      if (!want) return;
      const pts = faces.length === 1 ? faces[0] : null;
      // Lỗi chặn mọi tư thế: không thấy mặt, nhiều mặt, tối / chói, mặt quá nhỏ hay lệch khung (chỉ xét khi nhìn thẳng).
      const blocking = check.issues.find((i) => i !== "not_frontal" && (want === "front" || (i !== "off_center" && i !== "too_small")));
      if (!pts || blocking) {
        POSES.forEach((p) => { if (!shots.some((s) => s.pose === p)) held[p] = 0; });
        lastNose = null;
        setIssue(blocking ?? "no_face");
        return publish();
      }

      const { yaw, pitch } = headPose(pts);
      const pose: Pose = want === "any-side" ? sideOf(yaw) : want;
      const nose = { x: pts[1].x, y: pts[1].y };
      const steady = lastNose !== null && Math.hypot(nose.x - lastNose.x, nose.y - lastNose.y) < STEADY_MOVE;
      lastNose = nose;
      // Ảnh thẳng phải lấy ở khoảng cách gần (mặt to trong khung); ảnh nghiêng chỉ cần mặt đủ cao.
      const tall = pose === "front"
        ? (pts[454].x - pts[234].x) * v.videoWidth >= FRONT_MIN_FACE_WIDTH * Math.min(v.videoWidth, v.videoHeight)
        : (pts[152].y - pts[10].y) * v.videoHeight >= SIDE_MIN_FACE_HEIGHT * v.videoWidth;
      const tooFar = pose !== "front" && sideOf(yaw) === pose && Math.abs(yaw) > SIDE_YAW[1];
      setIssue(Math.abs(pitch) > 18 ? "pitch" : !tall ? "closer" : tooFar ? "too_far" : null);

      const good = poseReached(pose, yaw, pitch) && tall && steady;
      if (good) held[pose] += dt;
      else held[pose] = Math.max(0, held[pose] - dt);
      if (want === "any-side") held[pose === "left" ? "right" : "left"] = 0;
      if (best && (best.pose !== pose || held[pose] === 0)) best = null;

      if (good) {
        // Độ nét của vùng mặt trên ảnh thu nhỏ; chỉ chụp lại khung đầy đủ khi nó nét hơn khung đang giữ.
        const x0 = Math.max(0, Math.floor(pts[234].x * small.width)), x1 = Math.min(small.width, Math.ceil(pts[454].x * small.width));
        const y0 = Math.max(0, Math.floor(pts[10].y * small.height)), y1 = Math.min(small.height, Math.ceil(pts[152].y * small.height));
        const fw = Math.max(x1 - x0, 3), fh = Math.max(y1 - y0, 3);
        const face = small.getContext("2d", { willReadFrequently: true })!.getImageData(x0, y0, fw, fh).data;
        const score = laplacianVariance(toGray(face), fw, fh);
        if (!best || score > best.score) {
          best = { pose, score, canvas: toCanvas(v, v.videoWidth, v.videoHeight), landmarks: pts.map((p) => [p.x, p.y, p.z]) };
        }
      }

      if (held[pose] >= HOLD_MS[pose]) {
        const frame = best ?? { canvas: toCanvas(v, v.videoWidth, v.videoHeight), landmarks: pts.map((p) => [p.x, p.y, p.z]) };
        shots.push({ pose, canvas: frame.canvas, landmarks: frame.landmarks });
        best = null;
        held[pose] = 0;
        lastNose = null;
        setDone(shots.map((s) => s.pose));
        navigator.vibrate?.(30);
        if (shots.length === 3) {
          stopped = true;
          stream?.getTracks().forEach((track) => track.stop());
          const front = shots.find((s) => s.pose === "front")!;
          complete.current({
            front: { canvas: front.canvas, landmarks: front.landmarks },
            sides: shots.filter((s) => s.pose !== "front") as ScanResult["sides"],
          });
        }
      }
      publish(yaw);
    }

    function publish(yaw = 0) {
      const taken = (p: Pose) => shots.some((s) => s.pose === p);
      const side = (p: "left" | "right") => (taken(p) ? 1 : taken("front") ? Math.max(turnProgress(p, yaw) * 0.85, held[p] / HOLD_MS[p]) : 0);
      setProgress({ front: taken("front") ? 1 : held.front / HOLD_MS.front, left: side("left"), right: side("right") });
    }

    start();
    return () => {
      stopped = true;
      cancelAnimationFrame(raf);
      stream?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  const want = nextPose(done);
  const title =
    phase !== "live" ? "Đang mở camera…"
    : want === "front" ? "Nhìn thẳng vào camera"
    : want === "any-side" ? "Từ từ quay mặt sang trái"
    : want === "left" ? "Giờ quay mặt sang trái"
    : want === "right" ? "Giờ quay mặt sang phải"
    : "Xong rồi";
  const hint =
    phase !== "live" ? "Cho phép dùng camera khi được hỏi"
    : issue === "pitch" ? "Giữ đầu thẳng, đừng ngẩng hay cúi"
    : issue === "closer" ? "Đưa máy lại gần hơn một chút"
    : issue === "too_far" ? "Quay hơi quá — quay lại một chút rồi giữ yên"
    : issue ? ISSUE_TEXT[issue]
    : want === "front" ? "Bỏ kính (nếu có), giữ yên một chút…"
    : want === "any-side" || want === "left" ? "Tới khi vạch bên trái sáng hết"
    : want === "right" ? "Tới khi vạch bên phải sáng hết"
    : "";
  const arrow = phase === "live" && !issue ? (want === "any-side" || want === "left" ? "left" : want === "right" ? "right" : null) : null;

  if (phase === "denied" || phase === "unsupported" || phase === "failed") {
    return (
      <div className="fixed inset-0 z-50 grid place-items-center bg-[#171214] p-6 text-center text-white">
        <div className="max-w-sm">
          <h2 className="text-2xl font-semibold text-white">Chưa mở được camera</h2>
          <p className="mt-3 text-sm text-white/70">
            {phase === "denied" ? "Bạn cho phép trang dùng camera rồi thử lại nhé."
              : phase === "unsupported" ? "Trình duyệt này không mở được camera."
              : `Máy này chưa chạy được phần quét khuôn mặt. (Mã lỗi: ${errorCode})`}
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-2">
            {onCancel && (
              <button type="button" onClick={onCancel} className="h-11 rounded-full bg-white/10 px-5 text-sm font-medium">
                Quay lại
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-[#171214] text-white">
      <div className="flex items-center justify-between p-4">
        {onCancel ? (
          <button type="button" onClick={onCancel} aria-label="Đóng" className="grid size-10 place-items-center rounded-full bg-white/10">
            <X className="size-5" aria-hidden />
          </button>
        ) : <span className="size-10" />}
        <span className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 text-xs font-medium">
          <span className={`size-2 rounded-full ${light === "ok" ? "bg-emerald-400" : "bg-amber-400"}`} aria-hidden />
          {light === "ok" ? "Đủ sáng" : light === "dark" ? "Hơi tối" : "Bị chói"}
        </span>
      </div>

      <div className="relative mx-auto min-h-0 w-full max-w-md flex-1">
        <video ref={video} playsInline muted className="absolute inset-0 size-full -scale-x-100 object-cover" />
        {/* "meet": cả khung lẫn vòng vạch luôn nằm trọn trong vùng camera ở mọi cỡ màn hình; lớp phủ tối vẽ rộng hơn viewBox */}
        <svg viewBox={`0 0 ${VIEW.w} ${VIEW.h}`} preserveAspectRatio="xMidYMid meet" className="absolute inset-0 size-full" aria-hidden>
          <defs>
            <mask id="scan-window" maskUnits="userSpaceOnUse" x="-1000" y="-1000" width="2260" height="2326">
              <rect x="-1000" y="-1000" width="2260" height="2326" fill="white" />
              <ellipse cx={VIEW.cx} cy={VIEW.cy} rx={VIEW.rx} ry={VIEW.ry} fill="black" />
            </mask>
          </defs>
          <rect x="-1000" y="-1000" width="2260" height="2326" fill="#171214" fillOpacity="0.86" mask="url(#scan-window)" />
          <ellipse cx={VIEW.cx} cy={VIEW.cy} rx={VIEW.rx} ry={VIEW.ry} fill="none" stroke="white" strokeOpacity="0.85" strokeWidth="1.5" />
          {Array.from({ length: TICKS }, (_, i) => {
            const a = (i / TICKS) * 2 * Math.PI;
            const sx = Math.sin(a), cy = -Math.cos(a);
            const lit = tickLit(i, progress);
            return (
              <line
                key={i}
                x1={VIEW.cx + sx * TICK.x[0]} y1={VIEW.cy + cy * TICK.y[0]} x2={VIEW.cx + sx * TICK.x[1]} y2={VIEW.cy + cy * TICK.y[1]}
                stroke={lit ? "#ff5c8a" : "white"} strokeOpacity={lit ? 1 : 0.28} strokeWidth={lit ? 3 : 2} strokeLinecap="round"
                style={{ transition: "stroke 120ms, stroke-opacity 120ms", filter: lit ? "drop-shadow(0 0 3px #ff5c8a)" : undefined }}
                data-arc={arcOf(i)}
              />
            );
          })}
        </svg>
        {arrow && (
          <span className={`absolute top-[46%] ${arrow === "left" ? "left-3" : "right-3"} animate-pulse text-white`} aria-hidden>
            {arrow === "left" ? <ChevronLeft className="size-7" /> : <ChevronRight className="size-7" />}
          </span>
        )}
        {phase === "starting" && (
          <div className="absolute inset-0 grid place-items-center">
            <LoaderCircle className="size-8 animate-spin" aria-hidden />
          </div>
        )}
      </div>

      <div className="px-6 pt-2 pb-8 text-center">
        <p role="status" aria-live="polite" className="text-2xl font-semibold">{title}</p>
        <p className="mt-1 min-h-5 text-sm text-white/70">{hint}</p>
        <ol className="mt-5 flex justify-center gap-2" aria-label="Ba góc cần quét">
          {POSES.map((p) => {
            const ok = done.includes(p);
            const current = !ok && (want === p || (want === "any-side" && p === "left"));
            return (
              <li
                key={p}
                className={`inline-flex h-8 items-center gap-1 rounded-full px-3.5 text-sm font-medium ${
                  ok ? "bg-[#5a2a3a] text-white" : current ? "bg-white text-[#171214]" : "bg-white/10 text-white/70"
                }`}
              >
                {ok && <Check className="size-3.5" aria-hidden />} {CHIP[p]}
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}
