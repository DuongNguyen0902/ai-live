import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "studio-e2e-"));
const video = path.join(dir, "reference.mp4");
const audio = path.join(dir, "speech.wav");
test.beforeAll(() => {
  execFileSync("ffmpeg", [
    "-v",
    "error",
    "-y",
    "-f",
    "lavfi",
    "-i",
    "color=c=0xaccbdd:s=320x240:r=25:d=3",
    "-c:v",
    "libx264",
    "-pix_fmt",
    "yuv420p",
    video,
  ]);
  execFileSync("ffmpeg", [
    "-v",
    "error",
    "-y",
    "-f",
    "lavfi",
    "-i",
    "sine=frequency=660:duration=1.1",
    "-ar",
    "16000",
    audio,
  ]);
});
test.afterAll(() => fs.rmSync(dir, { recursive: true, force: true }));
test("CPU application: upload real media, preview, configure and navigate", async ({
  page,
}) => {
  const failures: string[] = [];
  page.on("pageerror", (error) => failures.push(error.message));
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Studio", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("GPU NOT CONNECTED", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Tạo video", exact: true }),
  ).toBeDisabled();
  await page
    .getByLabel("Tôi có quyền sử dụng khuôn mặt, giọng nói và video này.")
    .check();
  await page.getByLabel("Tải video mẫu", { exact: true }).setInputFiles(video);
  await expect(
    page.getByRole("button", { name: /reference.mp4/ }),
  ).toBeVisible();
  await page.getByLabel("Tải audio", { exact: true }).setInputFiles(audio);
  await expect(page.locator("audio")).toHaveAttribute(
    "src",
    /\/api\/v1\/assets\//,
  );
  await expect(page.locator("video")).toHaveAttribute(
    "src",
    /\/api\/v1\/assets\//,
  );
  await expect(
    page.getByRole("button", { name: "Tạo video", exact: true }),
  ).toBeDisabled();
  await page.getByRole("tab", { name: "Kịch bản → Giọng nói" }).click();
  await page
    .getByRole("button", { name: "Dùng kịch bản mẫu", exact: true })
    .click();
  await expect(page.getByLabel("Kịch bản tiếng Việt")).toHaveValue(
    /Xin chào mọi người/,
  );
  await page.getByRole("button", { name: "Mẫu phát âm", exact: true }).click();
  await expect(page.getByLabel("Kịch bản tiếng Việt")).toHaveValue(/Ba mẹ mua/);
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Thư viện video", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Thư viện video", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Benchmark", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Kết quả đối chiếu" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Chạy benchmark" }),
  ).toBeDisabled();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "GPU Monitor", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "GPU NOT CONNECTED" }),
  ).toBeVisible();
  await expect(page.getByText("Chưa có dữ liệu GPU")).toHaveCount(3);
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Cài đặt", exact: true })
    .click();
  await page.getByLabel("Giá GPU theo giờ (USD)", { exact: true }).fill("0.75");
  await page.getByRole("button", { name: "Lưu cài đặt" }).click();
  await expect(page.getByRole("status")).toContainText("Đã lưu");
  await page.reload();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Cài đặt", exact: true })
    .click();
  await expect(
    page.getByLabel("Giá GPU theo giờ (USD)", { exact: true }),
  ).toHaveValue("0.75");
  expect(failures).toEqual([]);
});
test("mobile navigation stays usable without horizontal overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Studio", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "GPU Monitor", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "GPU Monitor", exact: true }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
});
test("real GPU browser acceptance", async ({ page }) => {
  test.skip(
    !process.env.STUDIO_GPU_VIDEO || !process.env.STUDIO_GPU_AUDIO,
    "Requires real GPU and explicitly supplied authorized media",
  );
  test.setTimeout(2 * 60 * 60 * 1000);
  await page.goto("/");
  await page
    .getByLabel("Tôi có quyền sử dụng khuôn mặt, giọng nói và video này.")
    .check();
  await page
    .getByLabel("Tải video mẫu", { exact: true })
    .setInputFiles(process.env.STUDIO_GPU_VIDEO!);
  await page
    .getByLabel("Tải audio", { exact: true })
    .setInputFiles(process.env.STUDIO_GPU_AUDIO!);
  const generate = page.getByRole("button", { name: "Tạo video", exact: true });
  await expect(generate).toBeEnabled();
  await generate.click();
  await expect(
    page.getByText("Video đã sẵn sàng", { exact: true }),
  ).toBeVisible({ timeout: 2 * 60 * 60 * 1000 });
  await expect(page.locator("video")).toHaveCount(2);
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Tải MP4", exact: true }).click();
  expect((await download).suggestedFilename()).toMatch(/\.mp4$/);
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Thư viện video", exact: true })
    .click();
  await expect(page.locator(".video-card").first()).toContainText("Quality");
});
