export type Asset = {
  id: string;
  kind: string;
  name: string;
  url: string;
  thumbnail_url: string | null;
  size_bytes: number;
  metadata: {
    duration: number;
    width?: number;
    height?: number;
    fps?: number;
    face_detection?: {
      status: string;
      single_face_rate: number;
      max_faces: number;
    };
    normalized_text?: string;
  };
  rights_confirmed: boolean;
};
export type Config = {
  preset: string;
  steps: number;
  guidance: number;
  seed: number;
  hourly_price: number;
  output_preset: string;
  duration_strategy: string;
  ai_label: boolean;
};
export type Job = {
  id: string;
  name: string;
  state: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  video_id: string;
  audio_id: string;
  config: Config;
  inference_seconds: number | null;
  total_seconds: number | null;
  peak_vram_mb: number | null;
  queue_position: number | null;
  eta_seconds?: number | null;
  cost: {
    estimated_gpu_usd: number | null;
    usd_per_video_minute: number | null;
    projected_usd_per_video_hour: number | null;
    real_time_factor: number | null;
  };
  output: {
    url: string;
    download_url: string;
    thumbnail_url: string | null;
    metadata: { duration: number; width: number; height: number; fps: number };
    technical: Record<string, unknown>;
  } | null;
};
export type GPU = {
  available: boolean;
  name: string | null;
  driver: string | null;
  total_mb: number | null;
  used_mb: number | null;
  free_mb: number | null;
  utilization: number | null;
  temperature: number | null;
  cuda_available: boolean;
  cuda_runtime: string | null;
  worker_online: boolean;
  model_ready: boolean;
  render_ready: boolean;
  cpu_only: boolean;
  model_error?: string;
  active_job?: string;
  history?: {
    created_at: string;
    used_mb: number | null;
    utilization: number | null;
    temperature: number | null;
  }[];
};
export type AppSettings = {
  gpu_hourly_price: number;
  tts_provider: string;
  max_clip_seconds: number;
  max_upload_mb: number;
  cpu_only: boolean;
  external_tts_configured: boolean;
};
export type Benchmark = {
  id: string;
  name: string;
  state: string;
  created_at: string;
  video_id: string;
  audio_id: string;
  musetalk_id: string | null;
  jobs: Job[];
  baseline: {
    id: string;
    engine: string;
    reviews: { scores: Record<string, number>; notes: string }[];
  }[];
};
export class ApiError extends Error {
  constructor(
    message: string,
    public code: string,
    public status = 0,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export const CONNECTION_MESSAGE =
  "Mất kết nối tới ứng dụng. Nếu dùng máy GPU từ xa, hãy kiểm tra SSH tunnel; nếu chạy local, hãy kiểm tra backend. Nội dung đang nhập vẫn được giữ trên trang.";

export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const upload = options.body instanceof FormData;
  const timeout = upload
    ? 600_000
    : options.method && options.method !== "GET"
      ? 150_000
      : 15_000;
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      ...options,
      signal: options.signal ?? AbortSignal.timeout(timeout),
      headers: {
        ...(upload ? {} : { "Content-Type": "application/json" }),
        ...options.headers,
      },
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    const name = error instanceof Error ? error.name : "";
    if (name === "TimeoutError" || name === "AbortError") {
      throw new ApiError(
        "Yêu cầu mất quá nhiều thời gian. Kiểm tra kết nối và Thư viện trước khi gửi lại để tránh tạo trùng job.",
        "REQUEST_TIMEOUT",
      );
    }
    throw new ApiError(CONNECTION_MESSAGE, "CONNECTION_LOST");
  }
  if (!response.ok) {
    let code = `HTTP_${response.status}`;
    let message =
      response.status >= 500
        ? "Máy chủ chưa phản hồi được yêu cầu. Kiểm tra backend và kết nối; nếu vừa gửi render, hãy kiểm tra Thư viện trước khi gửi lại."
        : `Yêu cầu không thành công (HTTP ${response.status}).`;
    try {
      const data = await response.json();
      message = data.error?.message || message;
      code = data.error?.code || code;
      if (data.error?.fields) message += `: ${data.error.fields.join(", ")}`;
    } catch {}
    throw new ApiError(message, code, response.status);
  }
  if (response.status === 204) return undefined as T;
  try {
    return await response.json();
  } catch {
    throw new ApiError(
      "Phản hồi máy chủ không hợp lệ. Kiểm tra kết nối tới backend trước khi gửi lại yêu cầu.",
      "INVALID_RESPONSE",
      response.status,
    );
  }
}
export const post = <T>(path: string, body: unknown) =>
  api<T>(path, { method: "POST", body: JSON.stringify(body) });
