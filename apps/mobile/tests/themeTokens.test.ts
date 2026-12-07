import { tokens } from "../src/theme/tokens";

describe("semantic mobile tokens", () => {
  it("implements the 00-bo-nhan-dien palette, typography, and contrast rules", () => {
    expect(tokens.color.bg).toBe("#F4F2EC");
    expect(tokens.color.ink).toBe("#16201B");
    expect(tokens.color.green).toBe("#2F6B45");
    expect(tokens.color.lime).toBe("#C8DC3C");
    expect(tokens.color.clay).toBe("#C45A32");
    expect(tokens.color.primary).toBe("#2F6B45");
    expect(tokens.color.warningText).toBe("#97411F");
    expect(tokens.color.warningSurface).toBe("#F7E6DD");
    expect(tokens.color.warning).not.toBe("#ffcc00");
    expect(tokens.font.regular).toBe("BeVietnamPro_400Regular");
    expect(tokens.font.monoSemibold).toBe("JetBrainsMono_600SemiBold");
    expect(tokens.size.touchTarget).toBeGreaterThanOrEqual(48);
  });
});
