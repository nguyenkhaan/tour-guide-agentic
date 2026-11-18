import { DEMO_UNAVAILABLE_COPY, demoSurfaces } from "../src/features/demo/demoSurfaces";

describe("missing-function coverage registry", () => {
  it("maps every documented function to a truthful surface", () => {
    expect(demoSurfaces.map((item) => item.id)).toEqual(Array.from({ length: 27 }, (_, index) => index + 1));
    for (const item of demoSurfaces) {
      expect(item.surface).toBeTruthy();
      expect(["api", "demo", "hidden"]).toContain(item.source);
      expect(item.route).toBeTruthy();
      expect(item.statusCopy).toBeTruthy();
      if (item.source === "demo") expect(item.statusCopy).toBe(DEMO_UNAVAILABLE_COPY);
    }
  });

  it("keeps booking hidden by default and rejects unsafe fixture content", () => {
    expect(demoSurfaces.find((item) => item.id === 11)?.source).toBe("hidden");
    expect(JSON.stringify(demoSurfaces)).not.toMatch(/approval|token|latitude|longitude|password|secret/i);
  });
});
