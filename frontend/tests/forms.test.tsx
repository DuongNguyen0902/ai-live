import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { UploadBox } from "../src/components/studio";
import { validateRender, money, seconds } from "../src/lib/utils";

describe("render eligibility", () => {
  it("requires consent, media and a real ready GPU", () => {
    expect(validateRender(true, true, false, true)).toMatch(/quyền/);
    expect(validateRender(false, true, true, true)).toMatch(/video/);
    expect(validateRender(true, false, true, true)).toMatch(/audio/);
    expect(validateRender(true, true, true, false)).toMatch(/GPU/);
    expect(validateRender(true, true, true, true)).toBeNull();
  });
  it("keeps unmeasured cost and time unavailable", () => {
    expect(money(null)).toBe("N/A");
    expect(seconds(null)).toBe("N/A");
    expect(money(0)).toBe("$0.0000");
  });
});
describe("consented file input", () => {
  it("blocks browsing and drop when consent is missing", () => {
    const onFile = vi.fn();
    render(
      <UploadBox
        kind="video"
        asset={null}
        disabled
        busy={false}
        onFile={onFile}
      />,
    );
    expect(screen.getByLabelText("Tải video mẫu")).toBeDisabled();
    fireEvent.drop(screen.getByRole("button"), {
      dataTransfer: { files: [new File(["test"], "video.mp4")] },
    });
    expect(onFile).not.toHaveBeenCalled();
  });
  it("forwards a chosen local audio file after consent", () => {
    const onFile = vi.fn();
    render(
      <UploadBox
        kind="audio"
        asset={null}
        disabled={false}
        busy={false}
        onFile={onFile}
      />,
    );
    const file = new File(["audio"], "speech.wav", { type: "audio/wav" });
    fireEvent.change(screen.getByLabelText("Tải audio"), {
      target: { files: [file] },
    });
    expect(onFile).toHaveBeenCalledWith(file);
  });
});
