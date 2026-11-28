// Kiểu dữ liệu của /api/v1/skin (backend/src/chatbot/api/routes/skin.py).

export type RegionId = "forehead" | "nose" | "right_cheek" | "left_cheek" | "chin";
export type Point = [number, number];

export type Zone = {
  label: string; // "dầu" | "thường" | "khô" | "chưa rõ"
  confidence: "thấp" | "trung bình" | "cao";
  basis: string; // "ảnh" | "câu trả lời" | "ảnh + câu trả lời"
  shine: number;
};

/** Một dấu hiệu mụn: khung [x1, y1, x2, y2] chuẩn hoá theo ảnh chứa nó; `closeup` = trên ảnh cận da (không biết vùng mặt). */
export type Detection = {
  box: [number, number, number, number];
  score: number;
  region: RegionId | "closeup";
  /** Loại tổn thương: closed_comedo, open_comedo, papule, pustule, nodule, atrophic_scar, hypertrophic_scar (mô hình cũ: không có). */
  kind?: string;
};

/** Số tổn thương theo nhóm của QĐ 75/QĐ-BYT (nhân mụn, tổn thương viêm, nang / cục) và sẹo. */
export type LesionGroups = { non_inflammatory: number; inflammatory: number; nodular: number; scars: number };

export type Regions = Partial<Record<RegionId, Point[]>>;

/** Vết thâm đỏ / thâm đen (đo màu so với da xung quanh): đường viền chuẩn hoá theo ảnh chứa nó. */
export type Mark = { kind: "red" | "dark"; outline: Point[]; area: number; strength: number };

/** Số đo theo từng ảnh ngoài ảnh thẳng: ảnh nghiêng (dấu hiệu mụn + vùng mặt) và ảnh cận da (dấu hiệu mụn); vết thâm của mọi
 *  ảnh theo tên ảnh. */
export type Measures = {
  marks?: Record<string, Mark[]>;
  sides?: Partial<Record<"left" | "right", { detections: Detection[]; regions: Regions; image_size: [number, number] }>>;
  closeups?: { detections: Detection[]; count: number; image_size: [number, number] }[];
};

export type QuestionItem = {
  id: "oil" | "tight" | "sensitive";
  text: string;
  options: { value: string; label: string }[];
};

export type Concern = {
  id: string;
  label: string;
  level: string;
  basis?: string;
  /** Nơi thấy vấn đề, ví dụ "hai má", "mũi" (độ đỏ). */
  where?: string[];
  regions?: Partial<Record<RegionId, string>>;
};

export type SkinResult = {
  skin_types: string[];
  display_type: string;
  zones: { T: Zone; U: Zone };
  concerns: Concern[];
  acne_total: number;
  /** Mức mụn chung theo thang Bộ Y tế (nhẹ / vừa / nặng). */
  acne_level?: string;
  /** Số tổn thương theo nhóm (khi mô hình tách được loại). */
  lesions?: LesionGroups;
  see_doctor: boolean;
  /** Ảnh có nhiều vết sẹo rõ: hiện lời khuyên "mỹ phẩm chỉ hỗ trợ, sẹo lõm / sẹo lồi cần bác sĩ da liễu". */
  scar_care?: boolean;
  summary: string;
  /** Lời giải thích do Gemini viết từ số liệu; không có thì dùng `summary`. */
  explanation?: string;
  /** Ảnh đầu vào: các ảnh đã dùng, độ chi tiết của ảnh thẳng ("low" = mờ / mặt ở xa, có thể bỏ sót nốt nhỏ), ghi chú giới hạn. */
  capture?: Capture;
};

export type Capture = { views: number; photos?: string[]; detail: "ok" | "low"; sharpness: number; notes: string[] };

export type RoutineProduct = {
  product_id: string;
  product: string;
  category: string;
  brand: string | null;
  sale_price: number;
  original_price: number | null;
  rating: number | null;
  volume: string | null;
  image_url?: string | null;
  product_url?: string | null;
  reasons: string[];
};

export type RoutineStep = {
  step: string;
  title: string;
  primary: RoutineProduct;
  alternative: RoutineProduct | null;
};

export type Routine = { am: RoutineStep[]; pm: RoutineStep[]; weekly: RoutineStep[]; notes: string[] };

export type SkinAnalysis = {
  analysis_id: string;
  created_at: string;
  status: "draft" | "final";
  source: "phone" | "webcam" | "upload" | "scan";
  has_photo: boolean;
  /** Các ảnh đã phân tích, đúng thứ tự khách gửi: front, left, right, close-1, close-2, close-3. Máy chủ chỉ còn giữ ảnh khi
   *  `has_photo` (khách chọn lưu, hoặc đang ở bước câu hỏi). */
  photos: string[];
  /** false = kết quả của khách vãng lai, chưa nằm trong tài khoản nào. */
  in_account: boolean;
  outline: Point[] | null;
  quality: Record<string, number | boolean>;
  /** Vùng mặt và dấu hiệu mụn của ảnh thẳng (rỗng khi không có ảnh thẳng). */
  regions: Regions;
  detections: Detection[];
  acne_by_region: Record<RegionId, number>;
  /** Mức độ mụn do máy chủ tính (giao diện không tự tính lại): chung, theo vùng, số nốt trên từng ảnh cận. */
  acne_overview?: { level: string; regions: Partial<Record<RegionId, string>>; closeups?: number[] };
  measures?: Measures;
  zones: { T: Zone; U: Zone };
  questions: QuestionItem["id"][];
  question_items: QuestionItem[];
  answers: Record<string, string>;
  result: SkinResult | null;
  routine: Routine | null;
  max_price: number | null;
};

export type JourneyItem = {
  analysis_id: string;
  created_at: string;
  source: string;
  has_photo: boolean;
  /** Các ảnh đã phân tích của lần này, đúng thứ tự khách gửi; xem được khi `has_photo`. */
  photos: string[];
  display_type: string | null;
  skin_types: string[];
  acne_total: number;
  acne_level: string;
  acne_by_region: Record<RegionId, number>;
  concerns: { id: string; label: string; level: string }[];
};

export type Journey = { analyses: JourneyItem[]; last_outline: Point[] | null };

export const REGION_LABEL: Record<RegionId, string> = {
  forehead: "Trán",
  nose: "Mũi",
  right_cheek: "Má phải",
  left_cheek: "Má trái",
  chin: "Cằm",
};
