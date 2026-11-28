import { CalendarPlus } from "lucide-react";

type Props = {
  appointmentId: string;
  /** Classes of the button. */
  className: string;
};

/** "Thêm vào Google Calendar": mở trang tạo sự kiện của Google Calendar với đủ giờ, địa điểm và mã lịch hẹn. */
export function AddToCalendar({ appointmentId, className }: Props) {
  return (
    <a
      href={`/appointments/${encodeURIComponent(appointmentId)}/gcal`}
      target="_blank"
      rel="noreferrer noopener"
      className={className}
    >
      <CalendarPlus className="size-5 shrink-0" aria-hidden /> Thêm vào Google Calendar
    </a>
  );
}
