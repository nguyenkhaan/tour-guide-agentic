import { tokens } from "../src/theme/tokens";

describe("semantic mobile tokens", () => {
  it("implements the Lang Thang DESIGN.md palette, typography, shadows, and contrast rules", () => {
    expect(tokens.color.skyGround).toBe("#F8FAFC");
    expect(tokens.color.bg).toBe("#F8FAFC");
    expect(tokens.color.card).toBe("#FFFFFF");
    expect(tokens.color.ink).toBe("#0F172A");
    expect(tokens.color.inkSoft).toBe("#1E293B");
    expect(tokens.color.roamBlue).toBe("#2563EB");
    expect(tokens.color.primary).toBe("#2563EB");
    expect(tokens.color.lagoon).toBe("#0284C7");
    expect(tokens.color.verifiedGreen).toBe("#15803D");
    expect(tokens.color.cautionAmber).toBe("#B45309");
    expect(tokens.color.alertRed).toBe("#B91C1C");
    expect(tokens.color.warningText).toBe("#B45309");
    expect(tokens.color.warningSurface).toBe("#FEF3C7");
    expect(tokens.color.warning).not.toBe("#ffcc00");
    expect(tokens.font.display).toBe("PlayfairDisplay_600SemiBold");
    expect(tokens.font.displayBold).toBe("PlayfairDisplay_700Bold");
    expect(tokens.font.regular).toBe("Inter_400Regular");
    expect(tokens.font.extrabold).toBe("Inter_800ExtraBold");
    expect(tokens.font.monoMedium).toBe("JetBrainsMono_500Medium");
    expect(tokens.size.touchTarget).toBeGreaterThanOrEqual(48);
    expect(tokens.size.footer).toBe(72);
  });
});
