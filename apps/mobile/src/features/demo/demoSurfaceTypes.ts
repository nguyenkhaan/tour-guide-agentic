export type DemoSurfaceSource = "api" | "demo" | "hidden";

export type DemoSurface = {
  id: number;
  title: string;
  surface: string;
  source: DemoSurfaceSource;
  route: string;
  statusCopy: string;
};
