"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowDownToLine,
  ArrowLeftRight,
  ArrowRight,
  AudioLines,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock3,
  Copy,
  Cpu,
  Film,
  FlaskConical,
  FolderOpen,
  HardDrive,
  Info,
  LoaderCircle,
  Maximize,
  MonitorPlay,
  Play,
  Plus,
  RefreshCw,
  Settings2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Volume2,
  WandSparkles,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  api,
  post,
  type AppSettings,
  type Asset,
  type Benchmark,
  type Config,
  type GPU,
  type Job,
} from "@/lib/api";
import {
  cn,
  DEMO,
  money,
  PRESETS,
  PRONUNCIATION,
  seconds,
  STAGES,
  TERMINAL,
  validateRender,
} from "@/lib/utils";

type Page = "studio" | "library" | "benchmark" | "gpu" | "settings";
const NAV = [
  { id: "studio", name: "Studio", icon: MonitorPlay },
  { id: "library", name: "Thư viện video", icon: FolderOpen },
  { id: "benchmark", name: "Benchmark", icon: FlaskConical },
  { id: "gpu", name: "GPU Monitor", icon: Activity },
  { id: "settings", name: "Cài đặt", icon: Settings2 },
] as const;
const DEFAULT_CONFIG: Config = {
  preset: "Quality",
  steps: 30,
  guidance: 1.5,
  seed: 1247,
  hourly_price: 0.5,
  output_preset: "Original",
  duration_strategy: "reject",
  ai_label: false,
};
const REVIEW_LABELS: Record<string, string> = {
  vietnamese_lipsync: "Khẩu hình tiếng Việt",
  mouth_naturalness: "Chuyển động miệng",
  teeth_quality: "Môi và răng",
  identity: "Giữ khuôn mặt",
  temporal_consistency: "Nhất quán giữa frame",
  preservation: "Cơ thể và bối cảnh",
  overall: "Chất lượng tổng thể",
};

function Status({ state }: { state: string }) {
  return (
    <span
      className={cn(
        "status",
        state === "COMPLETED"
          ? "status-green"
          : ["FAILED", "INTERRUPTED"].includes(state)
            ? "status-red"
            : "status-neutral",
      )}
    >
      <span className="status-dot" />
      {STAGES[state] || state}
    </span>
  );
}
function Metric({
  label,
  value,
  detail,
}: {
  label: string;
  value: React.ReactNode;
  detail?: string;
}) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
      {detail && <small>{detail}</small>}
    </div>
  );
}
function SectionTitle({
  number,
  children,
  aside,
}: {
  number: string;
  children: React.ReactNode;
  aside?: React.ReactNode;
}) {
  return (
    <div className="section-title">
      <div>
        <span className="step-number">{number}</span>
        <h2>{children}</h2>
      </div>
      {aside}
    </div>
  );
}

export function UploadBox({
  kind,
  asset,
  disabled,
  busy,
  onFile,
}: {
  kind: "video" | "audio";
  asset: Asset | null;
  disabled: boolean;
  busy: boolean;
  onFile: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  return (
    <>
      <input
        aria-label={kind === "video" ? "Tải video mẫu" : "Tải audio"}
        ref={input}
        type="file"
        className="sr-only"
        disabled={disabled || busy}
        accept={kind === "video" ? ".mp4,.mov,.webm" : ".wav,.mp3,.m4a"}
        onChange={(e) => {
          if (e.target.files?.[0]) onFile(e.target.files[0]);
          e.target.value = "";
        }}
      />
      <button
        type="button"
        disabled={disabled || busy}
        className={cn("upload-zone", drag && "dragging", asset && "has-asset")}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          if (!disabled && !busy && e.dataTransfer.files[0])
            onFile(e.dataTransfer.files[0]);
        }}
      >
        {busy ? (
          <LoaderCircle className="spin" size={24} />
        ) : asset?.thumbnail_url ? (
          <img src={asset.thumbnail_url} alt="Video mẫu đã tải" />
        ) : (
          <span className="upload-icon">
            {kind === "video" ? <Film size={23} /> : <AudioLines size={23} />}
          </span>
        )}
        <strong>
          {busy
            ? "Đang tải và kiểm tra…"
            : asset
              ? asset.name
              : kind === "video"
                ? "Thả video của bạn vào đây"
                : "Chọn file âm thanh"}
        </strong>
        <span>
          {asset
            ? "Nhấn để thay file"
            : kind === "video"
              ? "MP4, MOV, WebM · Tối đa 1080p"
              : "WAV, MP3, M4A · Chuẩn hóa 16 kHz mono"}
        </span>
        {!asset && !busy && (
          <span className="upload-link">
            <Plus size={13} /> Chọn tệp
          </span>
        )}
      </button>
    </>
  );
}

function ComparePlayer({
  reference,
  result,
  referenceLabel = "Video mẫu",
}: {
  reference?: string;
  result?: string;
  referenceLabel?: string;
}) {
  const [split, setSplit] = useState(true);
  const left = useRef<HTMLVideoElement>(null);
  const right = useRef<HTMLVideoElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const follow = () => {
    if (
      left.current &&
      right.current &&
      Math.abs(left.current.currentTime - right.current.currentTime) > 0.15
    )
      left.current.currentTime = right.current.currentTime;
  };
  useEffect(() => {
    left.current?.pause();
    right.current?.pause();
  }, [reference, result]);
  return (
    <div className="player-block">
      <div className="preview-toolbar">
        <span className="eyebrow">KHÔNG GIAN XEM TRƯỚC</span>
        <div className="inline-actions">
          {result && (
            <button
              className={cn("icon-button", split && "selected")}
              aria-label="So sánh song song"
              onClick={() => setSplit(!split)}
            >
              <ArrowLeftRight size={16} />
            </button>
          )}
          <button
            className="icon-button"
            aria-label="Toàn màn hình"
            onClick={() => box.current?.requestFullscreen()}
          >
            <Maximize size={15} />
          </button>
        </div>
      </div>
      <div
        ref={box}
        className={cn("preview-stage", result && split && "split")}
      >
        {reference && (!result || split) ? (
          <div className="video-frame">
            <span className="frame-label">{referenceLabel}</span>
            <video
              key={reference}
              ref={left}
              src={reference}
              controls={!result}
              muted={!!result}
              playsInline
              preload="metadata"
            />
          </div>
        ) : null}
        {result ? (
          <div className="video-frame">
            <span className="frame-label frame-label-blue">LatentSync 1.6</span>
            <video
              key={result}
              ref={right}
              src={result}
              controls
              playsInline
              preload="metadata"
              onTimeUpdate={follow}
              onSeeked={follow}
              onPlay={() => {
                follow();
                left.current?.play().catch(() => {});
              }}
              onPause={() => left.current?.pause()}
            />
          </div>
        ) : !reference ? (
          <div className="preview-empty">
            <div className="preview-glyph">
              <MonitorPlay size={36} strokeWidth={1.2} />
              <span>
                <Play size={11} fill="currentColor" />
              </span>
            </div>
            <h3>Video của bạn bắt đầu từ đây</h3>
            <p>
              Thêm video mẫu và giọng đọc.
              <br />
              Xem kết quả khẩu hình ngay trong Studio.
            </p>
            <div className="format-pills">
              <span>MP4</span>
              <span>25 FPS</span>
              <span>Giữ khung hình gốc</span>
            </div>
          </div>
        ) : null}
      </div>
      <div className="preview-footer">
        <span>
          <span className="tiny-dot" />
          {result
            ? "Điều khiển video kết quả để đồng bộ phát"
            : "Xem trước video mẫu"}
        </span>
        <span>{result ? "Audio từ kết quả" : "Chưa có kết quả render"}</span>
      </div>
    </div>
  );
}

function ReviewDialog({
  jobId,
  baselineId,
  onClose,
  onSaved,
}: {
  jobId?: string;
  baselineId?: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [scores, setScores] = useState<Record<string, number>>({});
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save() {
    setBusy(true);
    try {
      await post("/quality/review", {
        ...(jobId ? { job_id: jobId } : { benchmark_result_id: baselineId }),
        scores,
        notes,
      });
      onSaved();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="modal-backdrop">
      <section
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="review-title"
      >
        <div className="row-between">
          <div>
            <span className="eyebrow">HUMAN REVIEW</span>
            <h2 id="review-title">Đánh giá chất lượng video</h2>
          </div>
          <button className="icon-button" onClick={onClose} aria-label="Đóng">
            <X size={19} />
          </button>
        </div>
        <p className="muted">
          Chấm 1–10 sau khi xem và nghe video. Điểm này được lưu riêng với số đo
          kỹ thuật.
        </p>
        <div className="review-fields">
          {Object.entries(REVIEW_LABELS).map(([key, label]) => (
            <label key={key}>
              {label}
              <select
                required
                aria-label={label}
                value={scores[key] || ""}
                onChange={(e) =>
                  setScores({ ...scores, [key]: +e.target.value })
                }
              >
                <option value="">Chọn điểm</option>
                {Array.from({ length: 10 }, (_, i) => (
                  <option key={i} value={i + 1}>
                    {i + 1}/10
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
        <label className="field-label">
          Ghi chú
          <textarea
            value={notes}
            maxLength={3000}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Chú ý âm b, m, p, độ tự nhiên của răng và chuyển động đầu…"
          />
        </label>
        {error && (
          <p role="alert" className="error-text">
            {error}
          </p>
        )}
        <Button
          onClick={save}
          disabled={Object.keys(scores).length !== 7 || busy}
        >
          {busy ? (
            <LoaderCircle className="spin" size={15} />
          ) : (
            <Check size={15} />
          )}{" "}
          Lưu đánh giá
        </Button>
      </section>
    </div>
  );
}

export default function Studio() {
  const [estimate, setEstimate] = useState<{
    available: boolean;
    sample_count: number;
    estimated_seconds: number | null;
    estimated_gpu_usd: number | null;
  } | null>(null);
  const [page, setPage] = useState<Page>("studio");
  const [gpu, setGpu] = useState<GPU | null>(null);
  const [config, setConfig] = useState<Config>(DEFAULT_CONFIG);
  const [appSettings, setAppSettings] = useState<AppSettings | null>(null);
  const [settingsDraft, setSettingsDraft] = useState<AppSettings | null>(null);
  const settingsEdited = useRef(false);
  const initializedConfig = useRef(false);
  const [video, setVideo] = useState<Asset | null>(null);
  const [audio, setAudio] = useState<Asset | null>(null);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [rights, setRights] = useState(false);
  const [networkConsent, setNetworkConsent] = useState(false);
  const [audioTab, setAudioTab] = useState<"script" | "upload">("upload");
  const [script, setScript] = useState("");
  const [voice, setVoice] = useState("vi-VN-HoaiMyNeural");
  const [speed, setSpeed] = useState(0);
  const [uploading, setUploading] = useState("");
  const [ttsBusy, setTtsBusy] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ text: string; error: boolean } | null>(
    null,
  );
  const [apiError, setApiError] = useState("");
  const [connectionEpoch, setConnectionEpoch] = useState(0);
  const [job, setJob] = useState<Job | null>(null);
  const [logs, setLogs] = useState("");
  const [history, setHistory] = useState<Job[]>([]);
  const [review, setReview] = useState<{
    jobId?: string;
    baselineId?: string;
  } | null>(null);
  const [libraryStatus, setLibraryStatus] = useState("");
  const [libraryPreset, setLibraryPreset] = useState("");
  const [libraryDate, setLibraryDate] = useState("");
  const [renderName, setRenderName] = useState("Video thử nghiệm");
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [clock, setClock] = useState(Date.now());
  const [benchmarks, setBenchmarks] = useState<Benchmark[]>([]);
  const [selectedBenchmark, setSelectedBenchmark] = useState<Benchmark | null>(
    null,
  );
  const [benchPresets, setBenchPresets] = useState([
    "Quality",
    "Lip-Sync Priority",
  ]);
  const [baseline, setBaseline] = useState<Asset | null>(null);
  const [baselineConfirmed, setBaselineConfirmed] = useState(false);
  const [benchPreview, setBenchPreview] = useState<Job | null>(null);
  const notify = (text: string, error = false) => setNotice({ text, error });
  const refreshAssets = useCallback(
    async () => setAssets(await api<Asset[]>("/assets")),
    [],
  );
  const refreshJobs = useCallback(async () => {
    const params = new URLSearchParams();
    if (libraryStatus) params.set("status", libraryStatus);
    if (libraryPreset) params.set("preset", libraryPreset);
    if (libraryDate) params.set("after", `${libraryDate}T00:00:00Z`);
    setHistory(await api<Job[]>(`/renders?${params}`));
  }, [libraryStatus, libraryPreset, libraryDate]);
  useEffect(() => {
    let live = true;
    let connected = false;
    let polling = false;
    async function poll() {
      if (polling) return;
      polling = true;
      try {
        const data = await api<GPU>("/system/gpu");
        if (live) {
          setGpu(data);
          setApiError("");
          if (!connected) setConnectionEpoch((value) => value + 1);
          connected = true;
        }
      } catch (error) {
        connected = false;
        if (live) {
          setGpu(null);
          setApiError((error as Error).message);
        }
      } finally {
        polling = false;
      }
    }
    poll();
    const id = setInterval(poll, 5000);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, []);
  useEffect(() => {
    if (!connectionEpoch) return;
    api<AppSettings>("/settings")
      .then((s) => {
        setAppSettings(s);
        if (!settingsEdited.current) setSettingsDraft(s);
        if (!initializedConfig.current) {
          setConfig((c) => ({ ...c, hourly_price: s.gpu_hourly_price }));
          initializedConfig.current = true;
        }
      })
      .catch(() => {});
    refreshAssets().catch(() => {});
  }, [refreshAssets, connectionEpoch]);
  useEffect(() => {
    const id = setInterval(() => setClock(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  useEffect(() => {
    if (!notice) return;
    const id = setTimeout(() => setNotice(null), 7000);
    return () => clearTimeout(id);
  }, [notice]);
  useEffect(() => {
    if (page !== "library") return;
    refreshJobs().catch((e) => notify(e.message, true));
    const id = setInterval(() => refreshJobs().catch(() => {}), 5000);
    return () => clearInterval(id);
  }, [page, refreshJobs]);
  useEffect(() => {
    if (!job || TERMINAL.includes(job.state)) return;
    const id = setInterval(() => {
      api<Job>(`/renders/${job.id}`)
        .then(setJob)
        .catch(() => {});
      api<{ logs: string }>(`/renders/${job.id}/logs`)
        .then((d) => setLogs(d.logs))
        .catch(() => {});
    }, 2500);
    return () => clearInterval(id);
  }, [job?.id, job?.state]);
  useEffect(() => {
    if (page !== "benchmark") return;
    async function poll() {
      try {
        const data = await api<Benchmark[]>("/benchmarks");
        setBenchmarks(data);
        setSelectedBenchmark((old) =>
          old ? data.find((b) => b.id === old.id) || old : data[0] || null,
        );
      } catch {}
    }
    poll();
    const id = setInterval(poll, 5000);
    return () => clearInterval(id);
  }, [page]);
  useEffect(() => {
    if (!video || !audio) {
      setEstimate(null);
      return;
    }
    const params = new URLSearchParams({
      video_id: video.id,
      audio_id: audio.id,
      steps: String(config.steps),
      guidance: String(config.guidance),
      output_preset: config.output_preset,
      hourly_price: String(config.hourly_price),
    });
    api<{
      available: boolean;
      sample_count: number;
      estimated_seconds: number | null;
      estimated_gpu_usd: number | null;
    }>(`/estimates?${params}`)
      .then(setEstimate)
      .catch(() => setEstimate(null));
  }, [
    video?.id,
    audio?.id,
    config.steps,
    config.guidance,
    config.output_preset,
    config.hourly_price,
    job?.state,
  ]);
  const active = !!job && !TERMINAL.includes(job.state);
  const block =
    apiError || validateRender(!!video, !!audio, rights, !!gpu?.render_ready);
  const ttsBlock = apiError
    ? "Khôi phục kết nối tới ứng dụng để tạo giọng đọc."
    : !appSettings
      ? "Đang tải cấu hình giọng đọc…"
      : appSettings.tts_provider === "disabled"
        ? "TTS đang tắt. Bật Edge TTS demo trong Cài đặt, hoặc tải audio có sẵn."
        : !rights
          ? "Xác nhận quyền sử dụng nội dung ở đầu form để tạo giọng đọc."
          : !networkConsent
            ? "Đồng ý gửi văn bản đến nhà cung cấp TTS để tạo giọng đọc."
            : !script.trim()
              ? "Nhập kịch bản để tạo giọng đọc."
              : null;
  const patch = (value: Partial<Config>) =>
    setConfig((c) => ({ ...c, ...value }));
  async function upload(
    file: File,
    kind: "video" | "audio",
    isBaseline = false,
  ) {
    if (!rights) {
      notify("Hãy xác nhận quyền sử dụng trước khi tải tệp.", true);
      return;
    }
    const ext = file.name.split(".").pop()?.toLowerCase();
    const allowed =
      kind === "video" ? ["mp4", "mov", "webm"] : ["wav", "mp3", "m4a"];
    if (!allowed.includes(ext || "")) {
      notify("Định dạng tệp không được hỗ trợ", true);
      return;
    }
    if (file.size > (appSettings?.max_upload_mb || 250) * 1024 ** 2) {
      notify("File vượt giới hạn dung lượng", true);
      return;
    }
    setUploading(isBaseline ? "baseline" : kind);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("rights_confirmed", "true");
      const asset = await api<Asset>(`/assets/${kind}`, {
        method: "POST",
        body: form,
      });
      if (isBaseline) {
        setBaseline(asset);
        setBaselineConfirmed(false);
      } else if (kind === "video") setVideo(asset);
      else setAudio(asset);
      await refreshAssets();
      notify("Đã tải và kiểm tra media.");
    } catch (e) {
      notify((e as Error).message, true);
    } finally {
      setUploading("");
    }
  }
  async function generateAudio() {
    if (ttsBlock) return;
    setTtsBusy(true);
    try {
      const result = await post<Asset>("/tts/generate", {
        text: script,
        voice,
        speed,
        network_consent: networkConsent,
        rights_confirmed: rights,
      });
      setAudio(result);
      await refreshAssets();
      notify("Giọng đọc đã sẵn sàng để nghe thử.");
    } catch (e) {
      notify((e as Error).message, true);
    } finally {
      setTtsBusy(false);
    }
  }
  function requestBody() {
    return {
      name: renderName,
      video_id: video?.id,
      audio_id: audio?.id,
      ...config,
      rights_confirmed: rights,
    };
  }
  async function generate() {
    if (block) {
      notify(block, true);
      return;
    }
    setBusy(true);
    try {
      const result = await post<Job>("/renders", requestBody());
      setJob(result);
      setLogs("");
      notify("Đã gửi video vào hàng đợi.");
    } catch (e) {
      notify((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  async function loadJob(j: Job, duplicate = false) {
    try {
      const [v, a] = await Promise.all([
        api<Asset>(`/assets/${j.video_id}`),
        api<Asset>(`/assets/${j.audio_id}`),
      ]);
      setVideo(v);
      setAudio(a);
      setConfig(j.config);
      setRenderName(j.name);
      setJob(duplicate ? null : j);
      setLogs("");
      setPage("studio");
      if (!duplicate)
        api<{ logs: string }>(`/renders/${j.id}/logs`).then((d) =>
          setLogs(d.logs),
        );
    } catch (e) {
      notify((e as Error).message, true);
    }
  }
  async function removeJob() {
    if (!deleteId) return;
    try {
      await api(`/renders/${deleteId}`, { method: "DELETE" });
      setDeleteId(null);
      await refreshJobs();
      if (job?.id === deleteId) setJob(null);
      notify("Đã xóa video.");
    } catch (e) {
      notify((e as Error).message, true);
    }
  }
  async function startBenchmark() {
    if (block) {
      notify(block, true);
      return;
    }
    setBusy(true);
    try {
      const b = await post<Benchmark>("/benchmarks", {
        ...requestBody(),
        name: `Benchmark · ${new Date().toLocaleDateString("vi-VN")}`,
        presets: benchPresets,
        musetalk_id: baseline?.id || null,
        baseline_confirmed: baselineConfirmed,
      });
      setSelectedBenchmark(b);
      setBenchmarks((old) => [b, ...old]);
      notify("Các profile sẽ render lần lượt trên một GPU.");
    } catch (e) {
      notify((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  async function saveSettings() {
    if (!settingsDraft) return;
    setBusy(true);
    try {
      const updated = await api<AppSettings>("/settings", {
        method: "PATCH",
        body: JSON.stringify({
          gpu_hourly_price: settingsDraft.gpu_hourly_price,
          tts_provider: settingsDraft.tts_provider,
        }),
      });
      setAppSettings(updated);
      setSettingsDraft(updated);
      settingsEdited.current = false;
      patch({ hourly_price: updated.gpu_hourly_price });
      notify("Đã lưu cài đặt.");
    } catch (e) {
      notify((e as Error).message, true);
    } finally {
      setBusy(false);
    }
  }
  const title = NAV.find((n) => n.id === page)?.name;
  const headerDescriptions: Record<Page, string> = {
    studio: "Biến giọng nói thành chuyển động tự nhiên.",
    library: "Những thước phim và cấu hình bạn đã tạo.",
    benchmark: "Cùng đầu vào. Đo chất lượng và chi phí thực tế.",
    gpu: "Theo dõi phần cứng từ GPU worker của bạn.",
    settings: "Tùy chỉnh môi trường thử nghiệm của bạn.",
  };
  const elapsed = job?.started_at
    ? ((job.finished_at ? new Date(job.finished_at).getTime() : clock) -
        new Date(
          job.started_at.endsWith("Z") || job.started_at.includes("+")
            ? job.started_at
            : job.started_at + "Z",
        ).getTime()) /
      1000
    : null;
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="AI Video Studio">
          <span className="brand-icon">
            <Film size={21} />
          </span>
          <span>
            Video Studio<small>LATENTSYNC 1.6</small>
          </span>
        </a>
        <span className="nav-caption">KHÔNG GIAN LÀM VIỆC</span>
        <nav aria-label="Điều hướng chính">
          {NAV.map((n) => (
            <button
              key={n.id}
              className={cn("nav-item", page === n.id && "active")}
              onClick={() => setPage(n.id)}
              aria-current={page === n.id ? "page" : undefined}
            >
              <n.icon size={18} />
              {n.name}
              {page === n.id && <span className="nav-dot" />}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="local-badge">
            <ShieldCheck size={15} />
            <span>Xử lý video nội bộ</span>
          </div>
          <button className="hardware-card" onClick={() => setPage("gpu")}>
            <span
              className={cn(
                "hardware-symbol",
                gpu?.render_ready && "connected",
              )}
            >
              <Cpu size={19} />
            </span>
            <div>
              <strong>{gpu?.name || "Chưa kết nối GPU"}</strong>
              <small>
                {gpu?.render_ready
                  ? "Sẵn sàng render"
                  : gpu?.available
                    ? "Kiểm tra worker và model"
                    : "CPU development mode"}
              </small>
            </div>
            <ChevronRight size={14} />
          </button>
          <span className="sidebar-footnote">
            Self-hosted · Proof of concept
          </span>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="breadcrumb">
            Không gian làm việc <ChevronRight size={12} />
            <strong>{title}</strong>
          </div>
          <div className="topbar-right">
            <span className="poc-badge">POC</span>
            <span className="top-status">
              <span
                className={cn(
                  "status-dot",
                  gpu?.render_ready ? "green-dot" : "amber-dot",
                )}
              />
              {gpu?.render_ready ? "GPU sẵn sàng" : "GPU chưa sẵn sàng"}
            </span>
          </div>
        </header>
        <main>
          <div className="page-heading">
            <div>
              <div className="heading-eyebrow">AI VIDEO STUDIO</div>
              <h1>{title}</h1>
              <p>{headerDescriptions[page]}</p>
            </div>
            {page === "studio" ? (
              <div className="model-pill">
                <span className="model-mark">
                  <Sparkles size={15} />
                </span>
                <div>
                  LatentSync <b>1.6</b>
                  <small>512px face · Offline rendering</small>
                </div>
                <ChevronDown size={13} />
              </div>
            ) : page === "library" ? (
              <Button
                onClick={() => {
                  setPage("studio");
                  setJob(null);
                }}
              >
                <Plus size={16} /> Video mới
              </Button>
            ) : null}
          </div>
          {apiError && (
            <div className="banner banner-error" role="alert">
              <Info size={17} />
              {apiError}
            </div>
          )}
          {!apiError && !gpu?.render_ready && page === "studio" && (
            <div className="banner">
              <Cpu size={17} />
              <div>
                <strong>
                  {gpu?.available
                    ? "GPU worker chưa sẵn sàng"
                    : "GPU NOT CONNECTED"}
                </strong>
                <span>
                  Bạn vẫn có thể tải media, nghe thử audio và chuẩn bị cấu hình.
                </span>
              </div>
              <button onClick={() => setPage("gpu")}>
                Kiểm tra kết nối <ArrowRight size={14} />
              </button>
            </div>
          )}
          {page === "studio" && (
            <div className="studio-grid">
              <section className="input-panel panel">
                <SectionTitle number="01">Đầu vào</SectionTitle>
                <label className="rights-check">
                  <input
                    type="checkbox"
                    checked={rights}
                    onChange={(e) => setRights(e.target.checked)}
                  />
                  <span>
                    Tôi có quyền sử dụng khuôn mặt, giọng nói và video này.
                  </span>
                </label>
                <div className="subsection-heading">
                  <h3>Video mẫu</h3>
                  <span>Bắt buộc</span>
                </div>
                <UploadBox
                  kind="video"
                  asset={video}
                  disabled={!rights}
                  busy={uploading === "video"}
                  onFile={(f) => upload(f, "video")}
                />
                {video && (
                  <>
                    <div className="media-meta">
                      <span>{seconds(video.metadata.duration)}</span>
                      <span>
                        {video.metadata.width} × {video.metadata.height}
                      </span>
                      <span>{video.metadata.fps?.toFixed(0)} FPS</span>
                      <span>
                        {(video.size_bytes / 1024 ** 2).toFixed(1)} MB
                      </span>
                    </div>
                    <div className="face-note">
                      <ShieldCheck size={13} />
                      {video.metadata.face_detection?.status ===
                      "single_face_sampled"
                        ? "Đã tìm thấy 1 mặt trong mẫu kiểm tra"
                        : "Khuôn mặt sẽ được xác minh khi render"}
                    </div>
                  </>
                )}
                {assets.filter((a) => a.kind === "video").length > 0 && (
                  <label className="saved-select">
                    <select
                      aria-label="Video đã tải"
                      value={video?.id || ""}
                      onChange={(e) =>
                        setVideo(
                          assets.find((a) => a.id === e.target.value) || null,
                        )
                      }
                    >
                      <option value="">Chọn video đã tải…</option>
                      {assets
                        .filter((a) => a.kind === "video")
                        .map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.name}
                          </option>
                        ))}
                    </select>
                  </label>
                )}
                <div className="panel-divider" />
                <div className="subsection-heading">
                  <h3>Giọng đọc</h3>
                  <Volume2 size={15} />
                </div>
                <div
                  className="segmented"
                  role="tablist"
                  aria-label="Nguồn âm thanh"
                >
                  <button
                    role="tab"
                    aria-selected={audioTab === "script"}
                    onClick={() => setAudioTab("script")}
                    className={audioTab === "script" ? "selected" : ""}
                  >
                    Kịch bản → Giọng nói
                  </button>
                  <button
                    role="tab"
                    aria-selected={audioTab === "upload"}
                    onClick={() => setAudioTab("upload")}
                    className={audioTab === "upload" ? "selected" : ""}
                  >
                    Tải audio
                  </button>
                </div>
                {audioTab === "upload" ? (
                  <UploadBox
                    kind="audio"
                    asset={audio}
                    disabled={!rights}
                    busy={uploading === "audio"}
                    onFile={(f) => upload(f, "audio")}
                  />
                ) : (
                  <div className="tts-form">
                    <div className="row-between">
                      <span className="field-caption">Kịch bản tiếng Việt</span>
                      <button
                        className="text-button"
                        onClick={() => setScript(DEMO)}
                      >
                        Dùng kịch bản mẫu
                      </button>
                    </div>
                    <textarea
                      aria-label="Kịch bản tiếng Việt"
                      value={script}
                      maxLength={5000}
                      onChange={(e) => setScript(e.target.value)}
                      placeholder="Xin chào mọi người. Hôm nay mình sẽ…"
                    />
                    <div className="row-between">
                      <small className="muted">
                        {script.length}/5.000 ký tự
                      </small>
                      <button
                        className="text-button"
                        onClick={() => setScript(PRONUNCIATION)}
                      >
                        Mẫu phát âm
                      </button>
                    </div>
                    <label className="field-label">
                      Giọng đọc
                      <select
                        value={voice}
                        onChange={(e) => setVoice(e.target.value)}
                      >
                        <option value="vi-VN-HoaiMyNeural">Hoài My · Nữ</option>
                        <option value="vi-VN-NamMinhNeural">
                          Nam Minh · Nam
                        </option>
                      </select>
                    </label>
                    <label className="range-field">
                      <span>
                        Tốc độ{" "}
                        <b>
                          {speed > 0 ? "+" : ""}
                          {speed}%
                        </b>
                      </span>
                      <input
                        type="range"
                        aria-label="Tốc độ giọng đọc"
                        min={-30}
                        max={30}
                        step={5}
                        value={speed}
                        onChange={(e) => setSpeed(+e.target.value)}
                      />
                    </label>
                    <label className="rights-check">
                      <input
                        type="checkbox"
                        checked={networkConsent}
                        onChange={(e) => setNetworkConsent(e.target.checked)}
                      />
                      <span>
                        Đồng ý gửi văn bản đến nhà cung cấp TTS qua mạng.
                      </span>
                    </label>
                    <Button
                      variant="secondary"
                      className="full-width"
                      disabled={ttsBusy || !!ttsBlock}
                      onClick={generateAudio}
                    >
                      {ttsBusy ? (
                        <LoaderCircle size={15} className="spin" />
                      ) : (
                        <AudioLines size={15} />
                      )}{" "}
                      Tạo giọng đọc
                    </Button>
                    {ttsBlock && (
                      <p className="helper">
                        {ttsBlock}{" "}
                        {appSettings?.tts_provider === "disabled" && (
                          <button
                            className="text-button"
                            onClick={() => setPage("settings")}
                          >
                            Mở Cài đặt
                          </button>
                        )}
                      </p>
                    )}
                  </div>
                )}
                {audio && (
                  <div className="audio-preview">
                    <div className="row-between">
                      <span>
                        <AudioLines size={13} />{" "}
                        {seconds(audio.metadata.duration)}
                      </span>
                      <a
                        href={audio.url + "?download=true"}
                        download
                        aria-label="Tải audio đã chuẩn hóa"
                      >
                        <ArrowDownToLine size={14} />
                      </a>
                    </div>
                    <audio
                      key={audio.url}
                      controls
                      src={audio.url}
                      preload="metadata"
                    />
                  </div>
                )}
                {assets.filter((a) => a.kind === "audio").length > 0 && (
                  <label className="saved-select">
                    <select
                      aria-label="Audio đã tải"
                      value={audio?.id || ""}
                      onChange={(e) =>
                        setAudio(
                          assets.find((a) => a.id === e.target.value) || null,
                        )
                      }
                    >
                      <option value="">Chọn audio đã tải…</option>
                      {assets
                        .filter((a) => a.kind === "audio")
                        .map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.name}
                          </option>
                        ))}
                    </select>
                  </label>
                )}
                <div className="input-tip">
                  <Info size={14} />
                  <p>
                    Dùng video chính diện, ánh sáng đều, tay không che miệng.
                    Clip POC tối đa {appSettings?.max_clip_seconds || 30} giây.
                  </p>
                </div>
              </section>
              <section className="preview-column">
                <ComparePlayer
                  reference={video?.url}
                  result={job?.output?.url}
                />
                {active && (
                  <div className="job-card">
                    <div className="row-between">
                      <div className="inline-actions">
                        <LoaderCircle size={18} className="spin blue-text" />
                        <strong>{STAGES[job.state]}</strong>
                      </div>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() =>
                          post<Job>(`/renders/${job.id}/cancel`, {})
                            .then(setJob)
                            .catch((e) => notify(e.message, true))
                        }
                      >
                        <X size={14} /> Hủy
                      </Button>
                    </div>
                    <div
                      className="indeterminate"
                      role="progressbar"
                      aria-label={STAGES[job.state]}
                    />
                    <div className="row-between muted">
                      <span>{seconds(elapsed)} đã trôi qua</span>
                      <span>
                        {job.queue_position
                          ? `Vị trí hàng đợi: ${job.queue_position}`
                          : job.eta_seconds != null
                            ? `Ước tính còn ${seconds(job.eta_seconds)}`
                            : "Tiến trình chưa có phần trăm chính xác"}
                      </span>
                    </div>
                  </div>
                )}
                {job?.error && (
                  <div className="banner banner-error">
                    <Info size={17} />
                    <span>{job.error}</span>
                  </div>
                )}
                {job?.output && (
                  <div className="result-card">
                    <div className="row-between">
                      <div className="inline-actions">
                        <CheckCircle2 className="green-text" size={19} />
                        <strong>Video đã sẵn sàng</strong>
                      </div>
                      <Status state={job.state} />
                    </div>
                    <div className="metric-grid">
                      <Metric
                        label="Thời gian inference"
                        value={seconds(job.inference_seconds)}
                      />
                      <Metric
                        label="GPU compute ước tính"
                        value={money(job.cost.estimated_gpu_usd)}
                      />
                      <Metric
                        label="Peak VRAM · NVML"
                        value={
                          job.peak_vram_mb
                            ? `${(job.peak_vram_mb / 1024).toFixed(1)} GB`
                            : "N/A"
                        }
                      />
                      <Metric
                        label="Real-time factor"
                        value={job.cost.real_time_factor?.toFixed(2) + "×"}
                      />
                    </div>
                    <div className="result-actions">
                      <Button asChild>
                        <a
                          href={job.output.download_url + "?download=true"}
                          download
                        >
                          <ArrowDownToLine size={15} /> Tải MP4
                        </a>
                      </Button>
                      <Button
                        variant="secondary"
                        onClick={() => setReview({ jobId: job.id })}
                      >
                        <SlidersHorizontal size={15} /> Đánh giá
                      </Button>
                    </div>
                    <details>
                      <summary>Kiểm tra kỹ thuật</summary>
                      <pre>{JSON.stringify(job.output.technical, null, 2)}</pre>
                    </details>
                  </div>
                )}
                {job && (
                  <details className="log-card">
                    <summary>
                      Nhật ký xử lý <ChevronDown size={14} />
                    </summary>
                    <pre>
                      {logs ||
                        "Chưa có log. Trạng thái sẽ cập nhật khi worker nhận job."}
                    </pre>
                  </details>
                )}
                {!job && (
                  <div className="workflow-card">
                    <div className="workflow-title">
                      <WandSparkles size={16} />
                      <h3>Từ video mẫu đến lời thoại mới</h3>
                    </div>
                    <div className="workflow-steps">
                      <div>
                        <span>1</span>
                        <strong>Thêm media</strong>
                        <small>Video và giọng đọc</small>
                      </div>
                      <ChevronRight size={14} />
                      <div>
                        <span>2</span>
                        <strong>Đồng bộ khẩu hình</strong>
                        <small>LatentSync 1.6</small>
                      </div>
                      <ChevronRight size={14} />
                      <div>
                        <span>3</span>
                        <strong>Xem và đối chiếu</strong>
                        <small>Chất lượng & chi phí</small>
                      </div>
                    </div>
                    <p>
                      Giữ chuyển động từ video mẫu. Độ tự nhiên và mức độ giữ
                      nguyên khuôn mặt cần được đánh giá trên từng kết quả.
                    </p>
                  </div>
                )}
                <div className="preview-note">
                  <ShieldCheck size={14} />
                  <span>Video và audio được xử lý trên máy chủ của bạn.</span>
                  <span>H.264 · AAC · 25 FPS</span>
                </div>
              </section>
              <aside className="settings-panel panel">
                <SectionTitle number="02">Cấu hình render</SectionTitle>
                <div className="engine-card">
                  <span className="engine-icon">
                    <Sparkles size={20} />
                  </span>
                  <div>
                    <strong>LatentSync 1.6</strong>
                    <small>ByteDance · Self-hosted</small>
                  </div>
                  <span className="locked-badge">PINNED</span>
                </div>
                <div className="hardware-summary">
                  <div>
                    <Cpu size={14} />
                    <span>{gpu?.name || "Chưa có GPU"}</span>
                  </div>
                  <span>
                    {gpu?.free_mb != null
                      ? `${(gpu.free_mb / 1024).toFixed(1)} GB VRAM trống`
                      : "Kết nối GPU để bắt đầu render"}
                  </span>
                </div>
                <div className="panel-divider" />
                <label className="field-label">
                  Chất lượng
                  <select
                    value={config.preset}
                    onChange={(e) =>
                      patch({
                        preset: e.target.value,
                        ...PRESETS[e.target.value],
                      })
                    }
                  >
                    {Object.keys(PRESETS).map((p) => (
                      <option key={p}>{p}</option>
                    ))}
                  </select>
                </label>
                <p className="helper">
                  {config.preset === "Quality"
                    ? "Cấu hình khởi đầu để kiểm thử hình ảnh và khẩu hình."
                    : "Profile thử nghiệm. Tăng steps hoặc guidance có thể tạo thêm biến dạng."}
                </p>
                <div className="config-summary">
                  <span>
                    Inference steps <b>{config.steps}</b>
                  </span>
                  <span>
                    Guidance scale <b>{config.guidance.toFixed(1)}</b>
                  </span>
                </div>
                <details className="advanced">
                  <summary>
                    <span>
                      <SlidersHorizontal size={14} /> Thiết lập nâng cao
                    </span>
                    <ChevronDown size={14} />
                  </summary>
                  <label className="field-label">
                    Inference steps
                    <input
                      type="number"
                      min={1}
                      max={50}
                      value={config.steps}
                      onChange={(e) => patch({ steps: +e.target.value })}
                    />
                  </label>
                  <label className="field-label">
                    Guidance scale
                    <input
                      type="number"
                      min={1}
                      max={2.5}
                      step={0.1}
                      value={config.guidance}
                      onChange={(e) => patch({ guidance: +e.target.value })}
                    />
                  </label>
                  <label className="field-label">
                    Random seed
                    <input
                      type="number"
                      min={0}
                      max={2147483647}
                      value={config.seed}
                      onChange={(e) => patch({ seed: +e.target.value })}
                    />
                  </label>
                  <label className="field-label">
                    Audio dài hơn video
                    <select
                      value={config.duration_strategy}
                      onChange={(e) =>
                        patch({ duration_strategy: e.target.value })
                      }
                    >
                      <option value="reject">Yêu cầu video dài hơn</option>
                      <option value="loop">
                        Lặp video · Có thể lộ điểm nối
                      </option>
                    </select>
                  </label>
                  {config.duration_strategy === "loop" && (
                    <p className="warning-text">
                      Video sẽ lặp nếu không đủ dài. Chuyển động có thể bị ngắt
                      tại điểm nối.
                    </p>
                  )}
                  <label className="rights-check">
                    <input
                      type="checkbox"
                      checked={config.ai_label}
                      onChange={(e) => patch({ ai_label: e.target.checked })}
                    />
                    <span>Thêm nhãn AI-generated lên video</span>
                  </label>
                </details>
                <div className="panel-divider" />
                <label className="field-label">
                  Tên video
                  <input
                    value={renderName}
                    maxLength={160}
                    onChange={(e) => setRenderName(e.target.value)}
                  />
                </label>
                <label className="field-label">
                  Xuất video
                  <select
                    value={config.output_preset}
                    onChange={(e) => patch({ output_preset: e.target.value })}
                  >
                    <option value="Original">MP4 · Kích thước gốc</option>
                    <option value="720p">MP4 · 720p</option>
                    <option value="1080p landscape">MP4 · 1080p ngang</option>
                    <option value="1080p portrait">
                      MP4 · 1080 × 1920 dọc
                    </option>
                  </select>
                </label>
                <p className="helper">
                  Độ phân giải xử lý khuôn mặt gốc: 512px. Kích thước xuất không
                  tăng chi tiết gốc của model.
                </p>
                <div className="cost-box">
                  <label>
                    Giá GPU / giờ{" "}
                    <div className="price-input">
                      <span>$</span>
                      <input
                        aria-label="Giá GPU theo giờ"
                        type="number"
                        min={0}
                        max={1000}
                        step={0.05}
                        value={config.hourly_price}
                        onChange={(e) =>
                          patch({ hourly_price: +e.target.value })
                        }
                      />
                      <span>USD</span>
                    </div>
                  </label>
                  <div className="row-between">
                    <span>Chi phí dự kiến</span>
                    <strong>
                      {estimate?.available
                        ? money(estimate.estimated_gpu_usd)
                        : "N/A"}
                    </strong>
                  </div>
                  <p>
                    {estimate?.available
                      ? `Khoảng ${seconds(estimate.estimated_seconds)} · từ ${estimate.sample_count} lần render tương đương. Chưa tính thời gian máy chủ nhàn rỗi.`
                      : "Cần ít nhất 3 lần render tương đương trên cùng GPU để ước tính."}
                  </p>
                </div>
                <Button
                  className="generate-button full-width"
                  disabled={!!block || busy || active || !renderName.trim()}
                  onClick={generate}
                >
                  {busy ? (
                    <LoaderCircle size={17} className="spin" />
                  ) : (
                    <WandSparkles size={17} />
                  )}{" "}
                  Tạo video
                </Button>
                <p className="generate-hint">
                  {active
                    ? "Worker đang xử lý video của bạn."
                    : block || "Sẵn sàng gửi vào hàng đợi GPU."}
                </p>
              </aside>
            </div>
          )}
          {page === "library" && (
            <section>
              <div className="filter-bar">
                <select
                  aria-label="Lọc trạng thái"
                  value={libraryStatus}
                  onChange={(e) => setLibraryStatus(e.target.value)}
                >
                  <option value="">Tất cả trạng thái</option>
                  {Object.entries(STAGES).map(([key, v]) => (
                    <option key={key} value={key}>
                      {v}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Lọc chất lượng"
                  value={libraryPreset}
                  onChange={(e) => setLibraryPreset(e.target.value)}
                >
                  <option value="">Tất cả profile</option>
                  {Object.keys(PRESETS).map((p) => (
                    <option key={p}>{p}</option>
                  ))}
                </select>
                <label>
                  Từ ngày{" "}
                  <input
                    aria-label="Lọc từ ngày"
                    type="date"
                    value={libraryDate}
                    onChange={(e) => setLibraryDate(e.target.value)}
                  />
                </label>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    refreshJobs().catch((e) => notify(e.message, true))
                  }
                >
                  <RefreshCw size={14} /> Làm mới
                </Button>
              </div>
              {history.length === 0 ? (
                <div className="large-empty panel">
                  <FolderOpen size={34} strokeWidth={1.2} />
                  <h2>Chưa có video trong thư viện</h2>
                  <p>
                    Video đã render sẽ xuất hiện ở đây cùng cấu hình và chi phí
                    thực tế.
                  </p>
                  <Button variant="secondary" onClick={() => setPage("studio")}>
                    <Plus size={15} /> Mở Studio
                  </Button>
                </div>
              ) : (
                <div className="library-grid">
                  {history.map((j) => (
                    <article className="video-card" key={j.id}>
                      <button
                        className="library-thumbnail"
                        onClick={() => loadJob(j)}
                        aria-label={`Xem ${j.name}`}
                      >
                        {j.output?.thumbnail_url ? (
                          <img src={j.output.thumbnail_url} alt={j.name} />
                        ) : (
                          <Film size={32} strokeWidth={1.2} />
                        )}
                        <Status state={j.state} />
                        {j.output && (
                          <span className="duration-badge">
                            {seconds(j.output.metadata.duration)}
                          </span>
                        )}
                      </button>
                      <div className="video-card-body">
                        <div className="row-between">
                          <h3>{j.name}</h3>
                          <button
                            className="icon-button danger"
                            onClick={() => setDeleteId(j.id)}
                            aria-label={`Xóa ${j.name}`}
                          >
                            <Trash2 size={15} />
                          </button>
                        </div>
                        <p>
                          {new Date(j.created_at).toLocaleString("vi-VN")} ·
                          LatentSync 1.6
                        </p>
                        <span className="preset-tag">{j.config.preset}</span>
                        <div className="library-stats">
                          <span>
                            <Clock3 size={13} />
                            {seconds(j.inference_seconds)}
                          </span>
                          <span>
                            <Cpu size={13} />
                            {j.peak_vram_mb
                              ? `${(j.peak_vram_mb / 1024).toFixed(1)} GB`
                              : "N/A"}
                          </span>
                          <span>{money(j.cost.estimated_gpu_usd)}</span>
                        </div>
                        <div className="card-actions">
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => loadJob(j)}
                          >
                            <ArrowLeftRight size={13} /> Xem & so sánh
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => loadJob(j, true)}
                            aria-label={`Nhân bản ${j.name}`}
                          >
                            <Copy size={14} />
                          </Button>
                          {j.output && (
                            <Button size="icon" variant="ghost" asChild>
                              <a
                                aria-label={`Tải ${j.name}`}
                                href={j.output.download_url + "?download=true"}
                                download
                              >
                                <ArrowDownToLine size={15} />
                              </a>
                            </Button>
                          )}
                        </div>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          )}
          {page === "benchmark" && (
            <div className="benchmark-layout">
              <section className="panel benchmark-input">
                <SectionTitle number="01">Thiết lập đối chiếu</SectionTitle>
                <p className="muted">
                  Dùng video và audio đang chọn trong Studio. Mỗi profile sẽ
                  chạy lần lượt.
                </p>
                <div className="benchmark-input-file">
                  <Film size={17} />
                  <div>
                    <strong>{video?.name || "Chưa chọn video mẫu"}</strong>
                    <small>
                      {video
                        ? seconds(video.metadata.duration)
                        : "Chọn trong Studio"}
                    </small>
                  </div>
                </div>
                <div className="benchmark-input-file">
                  <AudioLines size={17} />
                  <div>
                    <strong>{audio?.name || "Chưa chọn audio"}</strong>
                    <small>
                      {audio
                        ? seconds(audio.metadata.duration)
                        : "Chọn trong Studio"}
                    </small>
                  </div>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setPage("studio")}
                >
                  Thay đầu vào <ArrowRight size={14} />
                </Button>
                <div className="panel-divider" />
                <h3>Profile cần thử</h3>
                <div className="preset-checkboxes">
                  {Object.entries(PRESETS).map(([p, c]) => (
                    <label key={p}>
                      <input
                        type="checkbox"
                        checked={benchPresets.includes(p)}
                        onChange={(e) =>
                          setBenchPresets((old) =>
                            e.target.checked
                              ? [...old, p]
                              : old.filter((x) => x !== p),
                          )
                        }
                      />
                      <span>
                        {p}
                        <small>
                          {c.steps} steps · guidance {c.guidance}
                        </small>
                      </span>
                    </label>
                  ))}
                </div>
                <div className="panel-divider" />
                <h3>
                  MuseTalk đối chứng <small className="muted">Tùy chọn</small>
                </h3>
                <p className="helper">
                  Import video từ hệ thống hiện tại. Không cần cài thêm
                  MuseTalk.
                </p>
                <UploadBox
                  kind="video"
                  asset={baseline}
                  disabled={!rights}
                  busy={uploading === "baseline"}
                  onFile={(f) => upload(f, "video", true)}
                />
                {baseline && (
                  <label className="rights-check">
                    <input
                      type="checkbox"
                      checked={baselineConfirmed}
                      onChange={(e) => setBaselineConfirmed(e.target.checked)}
                    />
                    <span>
                      Tôi xác nhận MuseTalk dùng cùng video và audio với lần thử
                      này.
                    </span>
                  </label>
                )}
                <Button
                  className="full-width"
                  disabled={
                    !!block ||
                    busy ||
                    !benchPresets.length ||
                    !!(baseline && !baselineConfirmed)
                  }
                  onClick={startBenchmark}
                >
                  <FlaskConical size={16} /> Chạy benchmark
                </Button>
                <p className="generate-hint">
                  {block || "Kết quả sẽ chứa số đo thực tế của từng job."}
                </p>
              </section>
              <section className="benchmark-results">
                <div className="panel benchmark-result-header">
                  <div className="row-between">
                    <div>
                      <h2>Kết quả đối chiếu</h2>
                      <p className="muted">
                        Chỉ hiển thị số liệu đã đo. SyncNet: N/A cho đến khi
                        runtime được kiểm chứng.
                      </p>
                    </div>
                    {selectedBenchmark && (
                      <div className="inline-actions">
                        <Button size="sm" variant="secondary" asChild>
                          <a
                            href={`/api/v1/benchmarks/${selectedBenchmark.id}/export?format=csv`}
                          >
                            CSV <ArrowDownToLine size={14} />
                          </a>
                        </Button>
                        <Button size="sm" variant="ghost" asChild>
                          <a
                            href={`/api/v1/benchmarks/${selectedBenchmark.id}/export?format=json`}
                          >
                            JSON <ArrowDownToLine size={14} />
                          </a>
                        </Button>
                      </div>
                    )}
                  </div>
                  {benchmarks.length > 0 && (
                    <select
                      aria-label="Chọn lần benchmark"
                      value={selectedBenchmark?.id || ""}
                      onChange={(e) => {
                        setSelectedBenchmark(
                          benchmarks.find((b) => b.id === e.target.value) ||
                            null,
                        );
                        setBenchPreview(null);
                      }}
                    >
                      {benchmarks.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name} ·{" "}
                          {new Date(b.created_at).toLocaleString("vi-VN")}
                        </option>
                      ))}
                    </select>
                  )}
                </div>
                {!selectedBenchmark ? (
                  <div className="large-empty panel">
                    <FlaskConical size={35} strokeWidth={1.2} />
                    <h2>Một phép thử, nhiều cấu hình</h2>
                    <p>
                      Bắt đầu với Quality và Lip-Sync Priority để so sánh trực
                      tiếp khẩu hình tiếng Việt.
                    </p>
                  </div>
                ) : (
                  <>
                    <div className="table-wrap panel">
                      <table>
                        <thead>
                          <tr>
                            <th>Profile</th>
                            <th>Trạng thái</th>
                            <th>Render</th>
                            <th>VRAM</th>
                            <th>GPU USD</th>
                            <th>Lip-sync</th>
                            <th>Đánh giá</th>
                          </tr>
                        </thead>
                        <tbody>
                          {selectedBenchmark.musetalk_id && (
                            <tr>
                              <td>
                                MuseTalk 1.5<small>Video import</small>
                              </td>
                              <td>Đã nhập</td>
                              <td>N/A</td>
                              <td>N/A</td>
                              <td>N/A</td>
                              <td>N/A</td>
                              <td>
                                <button
                                  className="text-button"
                                  onClick={() =>
                                    setReview({
                                      baselineId:
                                        selectedBenchmark.baseline[0]?.id,
                                    })
                                  }
                                >
                                  Chấm điểm
                                </button>
                              </td>
                            </tr>
                          )}
                          {selectedBenchmark.jobs.map((j) => (
                            <tr key={j.id}>
                              <td>
                                <button
                                  className="text-button"
                                  disabled={!j.output}
                                  onClick={() => setBenchPreview(j)}
                                >
                                  {j.config.preset}
                                </button>
                              </td>
                              <td>
                                <Status state={j.state} />
                              </td>
                              <td>{seconds(j.inference_seconds)}</td>
                              <td>
                                {j.peak_vram_mb
                                  ? `${(j.peak_vram_mb / 1024).toFixed(1)} GB`
                                  : "N/A"}
                              </td>
                              <td>{money(j.cost.estimated_gpu_usd)}</td>
                              <td>N/A</td>
                              <td>
                                <button
                                  className="text-button"
                                  disabled={!j.output}
                                  onClick={() => setReview({ jobId: j.id })}
                                >
                                  Chấm điểm
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <ComparePlayer
                      reference={
                        selectedBenchmark.musetalk_id
                          ? `/api/v1/assets/${selectedBenchmark.musetalk_id}/content`
                          : `/api/v1/assets/${selectedBenchmark.video_id}/content`
                      }
                      result={
                        (benchPreview?.id
                          ? selectedBenchmark.jobs.find(
                              (j) => j.id === benchPreview.id,
                            )
                          : selectedBenchmark.jobs.find((j) => j.output)
                        )?.output?.url
                      }
                      referenceLabel={
                        selectedBenchmark.musetalk_id
                          ? "MuseTalk 1.5"
                          : "Video mẫu"
                      }
                    />
                    <div className="panel benchmark-guidance">
                      <h3>Đánh giá cùng một tiêu chuẩn</h3>
                      <p>
                        Khẩu hình tiếng Việt 35% · Môi/răng 20% · Khuôn mặt 15%
                        · Nhất quán 10% · Giữ video gốc 10% · Chi phí 5% · Tốc
                        độ 5%.
                      </p>
                      <p>
                        Điểm thủ công được lưu trong JSON/CSV. Chưa tính điểm
                        tổng khi chưa có thang quy đổi chi phí và tốc độ. Đối
                        chứng MuseTalk do người dùng xác nhận cùng nguồn; hệ
                        thống chưa tự chứng minh điều này.
                      </p>
                    </div>
                  </>
                )}
              </section>
            </div>
          )}
          {page === "gpu" && (
            <>
              <div className="gpu-heading-card panel">
                <span className="gpu-large-icon">
                  <Cpu size={32} />
                </span>
                <div>
                  <span className="eyebrow">GPU WORKER</span>
                  <h2>{gpu?.name || "GPU NOT CONNECTED"}</h2>
                  <p>
                    {gpu?.render_ready
                      ? "Phần cứng và model sẵn sàng cho inference."
                      : "Ứng dụng hoạt động ở chế độ chuẩn bị. Chưa thể render video."}
                  </p>
                </div>
                <span
                  className={cn(
                    "status",
                    gpu?.render_ready ? "status-green" : "status-neutral",
                  )}
                >
                  {gpu?.render_ready ? "Sẵn sàng" : "Chưa sẵn sàng"}
                </span>
              </div>
              <div className="gpu-metrics panel">
                <Metric
                  label="VRAM tổng"
                  value={
                    gpu?.total_mb != null
                      ? `${(gpu.total_mb / 1024).toFixed(1)} GB`
                      : "N/A"
                  }
                />
                <Metric
                  label="VRAM đang dùng"
                  value={
                    gpu?.used_mb != null
                      ? `${(gpu.used_mb / 1024).toFixed(1)} GB`
                      : "N/A"
                  }
                />
                <Metric
                  label="GPU utilization"
                  value={
                    gpu?.utilization != null ? `${gpu.utilization}%` : "N/A"
                  }
                />
                <Metric
                  label="Nhiệt độ"
                  value={
                    gpu?.temperature != null ? `${gpu.temperature}°C` : "N/A"
                  }
                />
              </div>
              <div className="monitor-grid">
                {(
                  [
                    {
                      key: "utilization",
                      label: "GPU utilization",
                      unit: "%",
                      max: 100,
                    },
                    {
                      key: "used_mb",
                      label: "VRAM sử dụng",
                      unit: "MB",
                      max: gpu?.total_mb || 24576,
                    },
                    {
                      key: "temperature",
                      label: "Nhiệt độ GPU",
                      unit: "°C",
                      max: 100,
                    },
                  ] as const
                ).map((c) => (
                  <div className="panel telemetry-card" key={c.key}>
                    <h3>{c.label}</h3>
                    <TelemetryChart
                      values={(gpu?.history || []).map((s) => s[c.key])}
                      max={c.max}
                      unit={c.unit}
                    />
                  </div>
                ))}
              </div>
              <div className="panel diagnostics">
                <h2>Trạng thái hệ thống</h2>
                <div className="diagnostic-grid">
                  {[
                    ["NVIDIA driver", gpu?.driver || "N/A"],
                    ["CUDA runtime", gpu?.cuda_runtime || "N/A"],
                    [
                      "PyTorch CUDA",
                      gpu?.cuda_available ? "AVAILABLE" : "UNAVAILABLE",
                    ],
                    ["GPU worker", gpu?.worker_online ? "ONLINE" : "OFFLINE"],
                    ["Model", "LatentSync 1.6 · 512px"],
                    [
                      "Checkpoint",
                      gpu?.model_ready ? "VERIFIED" : "CHƯA XÁC MINH",
                    ],
                    ["Job đang chạy", gpu?.active_job || "Không có"],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <span>{label}</span>
                      <strong>{value}</strong>
                    </div>
                  ))}
                </div>
                {gpu?.model_error && (
                  <p className="warning-text">{gpu.model_error}</p>
                )}
                <div className="terminal-hint">
                  <code>bash doctor.sh</code>
                  <p>
                    Chạy trên máy chủ để kiểm tra Docker, NVIDIA Container
                    Toolkit, CUDA và model.
                  </p>
                </div>
              </div>
            </>
          )}
          {page === "settings" && (
            <div className="settings-page">
              <section className="panel settings-section">
                <div className="setting-section-icon">
                  <Settings2 size={20} />
                </div>
                <div className="setting-section-content">
                  <h2>Cấu hình thử nghiệm</h2>
                  <p className="muted">
                    Giá GPU dùng cho các job mới. Mỗi job lưu lại giá tại thời
                    điểm tạo.
                  </p>
                  <label className="field-label">
                    Giá GPU theo giờ (USD)
                    <input
                      type="number"
                      min={0}
                      max={1000}
                      step={0.05}
                      value={settingsDraft?.gpu_hourly_price ?? 0.5}
                      onChange={(e) => {
                        settingsEdited.current = true;
                        setSettingsDraft((old) =>
                          old
                            ? { ...old, gpu_hourly_price: +e.target.value }
                            : old,
                        );
                      }}
                    />
                  </label>
                  <p className="helper">
                    Đây là chi phí GPU compute ước tính, không phải hóa đơn thuê
                    máy chủ. Thời gian thuê nhàn rỗi chưa được tính.
                  </p>
                </div>
              </section>
              <section className="panel settings-section">
                <div className="setting-section-icon">
                  <AudioLines size={20} />
                </div>
                <div className="setting-section-content">
                  <h2>Nhà cung cấp giọng đọc</h2>
                  <p className="muted">
                    Tải audio có sẵn luôn hoạt động, kể cả khi TTS tắt hoặc mất
                    mạng.
                  </p>
                  <label className="field-label">
                    TTS provider
                    <select
                      value={settingsDraft?.tts_provider || "disabled"}
                      onChange={(e) => {
                        settingsEdited.current = true;
                        setSettingsDraft((old) =>
                          old ? { ...old, tts_provider: e.target.value } : old,
                        );
                      }}
                    >
                      <option value="disabled">
                        Tắt · Chỉ dùng audio upload
                      </option>
                      <option value="edge">Edge TTS · Demo qua mạng</option>
                      <option value="external">
                        External TTS · HTTPS adapter
                      </option>
                    </select>
                  </label>
                  <div className="privacy-note">
                    <Info size={16} />
                    <p>
                      Edge TTS chỉ dành cho demo, phụ thuộc dịch vụ ngoài và
                      điều khoản sử dụng. Script được gửi qua mạng sau khi bạn
                      đồng ý. Chưa xác minh quyền sử dụng thương mại.
                    </p>
                  </div>
                  {settingsDraft?.tts_provider === "external" && (
                    <p className="helper">
                      {settingsDraft.external_tts_configured
                        ? "Đã cấu hình endpoint bên ngoài."
                        : "Quản trị viên cần đặt EXTERNAL_TTS_URL và EXTERNAL_TTS_KEY trong .env. Khóa không hiển thị trong trình duyệt."}
                    </p>
                  )}
                </div>
              </section>
              <section className="panel settings-section">
                <div className="setting-section-icon">
                  <HardDrive size={20} />
                </div>
                <div className="setting-section-content">
                  <h2>Môi trường & lưu trữ</h2>
                  <div className="diagnostic-grid">
                    <div>
                      <span>Chế độ</span>
                      <strong>
                        {appSettings?.cpu_only
                          ? "CPU development"
                          : "GPU rendering"}
                      </strong>
                    </div>
                    <div>
                      <span>Clip POC tối đa</span>
                      <strong>
                        {appSettings?.max_clip_seconds || 30} giây
                      </strong>
                    </div>
                    <div>
                      <span>Upload tối đa</span>
                      <strong>{appSettings?.max_upload_mb || 250} MB</strong>
                    </div>
                    <div>
                      <span>Lưu trữ</span>
                      <strong>Local persistent volumes</strong>
                    </div>
                  </div>
                  <p className="helper">
                    Thay đổi giới hạn và chế độ GPU trong .env rồi khởi động lại
                    dịch vụ. Video không được tự gửi ra ngoài. Không có
                    telemetry ngoài ứng dụng.
                  </p>
                </div>
              </section>
              <div className="settings-save">
                <Button onClick={saveSettings} disabled={!appSettings || busy}>
                  {busy ? (
                    <LoaderCircle size={15} className="spin" />
                  ) : (
                    <Check size={15} />
                  )}{" "}
                  Lưu cài đặt
                </Button>
              </div>
            </div>
          )}
          <footer className="workspace-footer">
            <span>
              AI Video Studio <span>·</span> LatentSync 1.6 POC
            </span>
            <span>Đánh giá chất lượng trên dữ liệu thực tế của bạn.</span>
          </footer>
        </main>
      </div>
      {notice && (
        <div
          className={cn("toast", notice.error && "toast-error")}
          role={notice.error ? "alert" : "status"}
        >
          {notice.error ? <Info size={18} /> : <CheckCircle2 size={18} />}
          <span>{notice.text}</span>
          <button aria-label="Đóng thông báo" onClick={() => setNotice(null)}>
            <X size={15} />
          </button>
        </div>
      )}
      {review && (
        <ReviewDialog
          {...review}
          onClose={() => setReview(null)}
          onSaved={() => notify("Đã lưu điểm đánh giá.")}
        />
      )}
      {deleteId && (
        <div className="modal-backdrop">
          <section
            className="modal small-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="delete-title"
          >
            <h2 id="delete-title">Xóa video này?</h2>
            <p>
              Video đầu ra và đánh giá liên quan sẽ bị xóa. Video dùng trong
              benchmark được giữ để đối chiếu.
            </p>
            <div className="inline-actions">
              <Button variant="secondary" onClick={() => setDeleteId(null)}>
                Giữ lại
              </Button>
              <Button variant="destructive" onClick={removeJob}>
                <Trash2 size={15} /> Xóa video
              </Button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

function TelemetryChart({
  values,
  max,
  unit,
}: {
  values: (number | null)[];
  max: number;
  unit: string;
}) {
  const measured = values
    .map((v, i) => ({ v, i }))
    .filter((p) => p.v != null) as { v: number; i: number }[];
  if (!measured.length)
    return (
      <div className="chart-empty">
        <Activity size={23} strokeWidth={1.1} />
        <p>Chưa có dữ liệu GPU</p>
        <small>Biểu đồ cập nhật từ NVML, không mô phỏng.</small>
      </div>
    );
  // Split at missing samples so unavailable telemetry is never bridged as a measurement.
  const segments: string[][] = [];
  let segment: string[] = [];
  values.forEach((v, i) => {
    if (v == null) {
      if (segment.length) segments.push(segment);
      segment = [];
    } else
      segment.push(
        `${20 + (i / Math.max(1, values.length - 1)) * 440},${140 - Math.min(v / max, 1) * 110}`,
      );
  });
  if (segment.length) segments.push(segment);
  return (
    <div className="chart">
      <span>
        {measured.at(-1)?.v.toFixed(0)} {unit}
      </span>
      <svg
        viewBox="0 0 480 165"
        role="img"
        aria-label={`Lịch sử số đo ${unit}`}
      >
        <path
          d="M20 30H460M20 85H460M20 140H460"
          stroke="#e6ebf0"
          strokeWidth="1"
          fill="none"
        />
        {segments.map((points, i) => (
          <polyline
            key={i}
            points={points.join(" ")}
            fill="none"
            stroke="#64a9d9"
            strokeWidth="2.5"
          />
        ))}
        {measured.length === 1 && (
          <circle
            cx="20"
            cy={140 - Math.min(measured[0].v / max, 1) * 110}
            r="3"
            fill="#64a9d9"
          />
        )}
      </svg>
      <small>Gần nhất · lấy mẫu 5 giây</small>
    </div>
  );
}
