import { expect, type Page } from "@playwright/test";

/** Controlled browser recognition events; no audio, permissions or paid services. */
export async function installVoiceFixture(page: Page) {
  await page.addInitScript(() => {
    const target = window as unknown as Record<string, unknown>;
    target.SpeechRecognition = class {
      onresult?: (event: unknown) => void;
      onend?: () => void;
      start() { target.voiceFixture = this; }
      stop() { this.onend?.(); }
      abort() { /* no microphone was opened by this fixture */ }
    };
  });
}

export async function checkVoiceDraft(page: Page, inputLabel: string, sendId: string) {
  const input = page.getByLabel(inputLabel, { exact: true });
  await input.fill("Xin hỏi");
  await page.getByRole("button", { name: "Nhập bằng giọng nói", exact: true }).click();
  const emit = (text: string) => page.evaluate((transcript) => {
    const recognition = (window as unknown as { voiceFixture: { onresult: (event: unknown) => void } }).voiceFixture;
    recognition.onresult({ results: [[{ transcript }]] });
  }, text);
  await emit("Ga Đà");
  await expect(input).toHaveValue("Xin hỏi Ga Đà");
  await emit("Ga Đà Lạt hoàn thành năm nào?");
  await expect(input).toHaveValue("Xin hỏi Ga Đà Lạt hoàn thành năm nào?");
  await expect(page.getByTestId(sendId)).toBeDisabled();
  await page.getByRole("button", { name: "Dừng nhập giọng nói", exact: true }).click();
  await expect(page.getByTestId(sendId)).toBeEnabled();
  await input.fill("");
}
