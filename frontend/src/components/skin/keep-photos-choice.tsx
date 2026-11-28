"use client";

/** Ô chọn lưu ảnh, mặc định KHÔNG chọn: không chọn thì máy chủ xoá ảnh ngay khi có kết quả, chỉ giữ số liệu. */
export function KeepPhotosChoice({ checked, onChange, disabled }: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-2xl border border-border bg-white px-4 py-3 text-sm has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-primary">
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 size-[18px] shrink-0 accent-primary"
      />
      <span>
        <span className="font-medium text-deep">Lưu ảnh để so sánh các lần sau</span>
        <span className="mt-0.5 block leading-relaxed text-muted-foreground">
          Không chọn thì ảnh bị xoá ngay khi có kết quả, chỉ lưu số liệu.
        </span>
      </span>
    </label>
  );
}
