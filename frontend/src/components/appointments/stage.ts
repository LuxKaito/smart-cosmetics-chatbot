export type Stage = "confirmed" | "upcoming" | "checked_in" | "completed" | "cancelled";

export const STEPS: { stage: Exclude<Stage, "cancelled">; label: string }[] = [
  { stage: "confirmed", label: "Đã xác nhận" },
  { stage: "upcoming", label: "Sắp diễn ra" },
  { stage: "checked_in", label: "Đã check-in" },
  { stage: "completed", label: "Đã hoàn thành" },
];

export const STAGE_PILL: Record<Stage, string> = {
  confirmed: "Lịch hẹn đã được xác nhận",
  upcoming: "Lịch hẹn sắp diễn ra",
  checked_in: "Bạn đã check-in",
  completed: "Lịch hẹn đã hoàn thành",
  cancelled: "Lịch hẹn đã huỷ",
};

export const STATUS_LABEL: Record<string, string> = {
  confirmed: "Đã xác nhận",
  cancelled: "Đã huỷ",
  completed: "Đã hoàn thành",
};

export const asStage = (value: string): Stage =>
  value in STAGE_PILL ? (value as Stage) : "confirmed";

/** The consultation note is a single string; show each line or ";"-separated part as a bullet. */
export const noteItems = (note: string) =>
  note
    .split(/\r?\n|;/)
    .map((s) => s.trim())
    .filter(Boolean);
