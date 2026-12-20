import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Studio from "../src/components/studio";
import { api, CONNECTION_MESSAGE } from "../src/lib/api";

vi.mock("../src/lib/api", async (original) => ({
  ...(await original<typeof import("../src/lib/api")>()),
  api: vi.fn(),
}));

afterEach(() => {
  vi.useRealTimers();
  vi.clearAllMocks();
});

describe("Studio reconnect", () => {
  it("only enables the chosen TTS provider after saving and keeps the script", async () => {
    let saved = {
      tts_provider: "disabled",
      gpu_hourly_price: 0.5,
      max_clip_seconds: 30,
    };
    vi.mocked(api).mockImplementation(async (path, options) => {
      if (path === "/system/gpu")
        return {
          available: false,
          render_ready: false,
          cpu_only: true,
        } as never;
      if (path === "/settings") {
        if (options?.method === "PATCH")
          saved = { ...saved, ...JSON.parse(options.body as string) };
        return saved as never;
      }
      return [] as never;
    });
    await act(async () => {
      render(<Studio />);
    });
    fireEvent.click(screen.getByRole("tab", { name: "Kịch bản → Giọng nói" }));
    fireEvent.change(screen.getByLabelText("Kịch bản tiếng Việt"), {
      target: { value: "Kịch bản chưa lưu." },
    });
    fireEvent.click(screen.getByLabelText(/Tôi có quyền sử dụng/));
    fireEvent.click(screen.getByLabelText(/Đồng ý gửi văn bản/));
    fireEvent.click(screen.getByRole("button", { name: "Mở Cài đặt" }));
    fireEvent.change(screen.getByRole("combobox", { name: "TTS provider" }), {
      target: { value: "edge" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Studio" }),
    );
    expect(
      screen.getByRole("button", { name: "Tạo giọng đọc" }),
    ).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Mở Cài đặt" }));
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Lưu cài đặt" }));
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Studio" }),
    );
    expect(screen.getByRole("button", { name: "Tạo giọng đọc" })).toBeEnabled();
    expect(screen.getByLabelText("Kịch bản tiếng Việt")).toHaveValue(
      "Kịch bản chưa lưu.",
    );
  });

  it("keeps the draft and reloads settings after connection returns", async () => {
    vi.useFakeTimers();
    let online = true;
    let settingsReads = 0;
    vi.mocked(api).mockImplementation(async (path) => {
      if (!online) throw new Error(CONNECTION_MESSAGE);
      if (path === "/system/gpu")
        return {
          available: false,
          render_ready: false,
          cpu_only: true,
        } as never;
      if (path === "/settings") {
        settingsReads++;
        return {
          tts_provider: "disabled",
          gpu_hourly_price: 0.5,
          max_clip_seconds: 30,
        } as never;
      }
      return [] as never;
    });
    await act(async () => {
      render(<Studio />);
    });
    fireEvent.click(screen.getByRole("tab", { name: "Kịch bản → Giọng nói" }));
    fireEvent.change(screen.getByLabelText("Kịch bản tiếng Việt"), {
      target: { value: "Giữ lại kịch bản này." },
    });
    expect(
      screen.getByRole("button", { name: "Mở Cài đặt" }),
    ).toBeInTheDocument();
    online = false;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(screen.getByRole("alert")).toHaveTextContent("SSH tunnel");
    online = true;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Kịch bản tiếng Việt")).toHaveValue(
      "Giữ lại kịch bản này.",
    );
    expect(settingsReads).toBe(2);
  });
});
