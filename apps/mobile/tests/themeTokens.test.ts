import { tokens } from "../src/theme/tokens";

describe("semantic mobile tokens", () => {
  it("keeps the blue-indigo base palette and compact warning contrast", () => {
    expect(tokens.color.primary).toBe("#4458C5");
    expect(tokens.color.warningText).toBe("#B45309");
    expect(tokens.color.warningSurface).toBe("#FFF7E6");
    expect(tokens.color.warning).not.toBe("#ffcc00");
    expect(tokens.size.touchTarget).toBeGreaterThanOrEqual(48);
  });
});
