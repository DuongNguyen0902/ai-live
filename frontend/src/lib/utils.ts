import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
export const seconds = (n?: number | null) =>
  n == null
    ? "N/A"
    : n < 60
      ? `${n.toFixed(1)} giây`
      : `${Math.floor(n / 60)}:${Math.floor(n % 60)
          .toString()
          .padStart(2, "0")}`;
export const money = (n?: number | null) =>
  n == null ? "N/A" : `$${n.toFixed(4)}`;
export const PRESETS: Record<string, { steps: number; guidance: number }> = {
  Economy: { steps: 20, guidance: 1.5 },
  Balanced: { steps: 25, guidance: 1.5 },
  Quality: { steps: 30, guidance: 1.5 },
  "Lip-Sync Priority": { steps: 30, guidance: 2 },
  "High Quality": { steps: 40, guidance: 2 },
  Experimental: { steps: 50, guidance: 2.5 },
};
export const DEMO =
  "Xin chào mọi người. Hôm nay mình sẽ giới thiệu đến các bạn một sản phẩm rất tiện lợi, phù hợp với nhu cầu sử dụng hằng ngày. Sản phẩm có thiết kế nhỏ gọn, màu sắc đẹp và mức giá chỉ từ hai trăm chín mươi chín nghìn đồng. Các bạn hãy cùng mình khám phá những tính năng nổi bật ngay sau đây nhé!";
export const PRONUNCIATION =
  "Ba mẹ mua một bộ bàn màu bạc. Bốn bạn mang một món quà. Minh muốn uống một ly nước. Hôm nay, cửa hàng có ưu đãi đặc biệt với mức giá một triệu hai trăm nghìn đồng.";
export const TERMINAL = ["COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"];
export const STAGES: Record<string, string> = {
  QUEUED: "Đang chờ",
  VALIDATING: "Kiểm tra đầu vào",
  PREPROCESSING: "Chuẩn hóa media",
  GENERATING_AUDIO: "Tạo giọng đọc",
  LOADING_MODEL: "Nạp model",
  RENDERING: "Đang render",
  POSTPROCESSING: "Xuất video",
  VALIDATING_OUTPUT: "Kiểm tra kết quả",
  COMPLETED: "Hoàn tất",
  FAILED: "Thất bại",
  CANCELLED: "Đã hủy",
  INTERRUPTED: "Bị gián đoạn",
};
export function validateRender(
  video: boolean,
  audio: boolean,
  rights: boolean,
  gpu: boolean,
) {
  if (!rights) return "Xác nhận quyền sử dụng nội dung";
  if (!video) return "Tải video mẫu để bắt đầu";
  if (!audio) return "Thêm audio hoặc tạo giọng đọc";
  if (!gpu) return "Kết nối GPU và chạy doctor.sh để render";
  return null;
}
