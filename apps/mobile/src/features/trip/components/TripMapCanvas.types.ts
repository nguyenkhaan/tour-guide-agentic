import type { MapLayerFilter, MapViewModel } from "../models/mapViewModel";

export interface TripMapCanvasHandle {
  focusPin: (pinId: string) => void;
  zoomIn: () => void;
  zoomOut: () => void;
  fitBounds: () => void;
}

export interface TripMapCanvasProps {
  model: MapViewModel;
  selectedPinId: string | null;
  activeLayer: MapLayerFilter;
  onSelectPin: (pinId: string) => void;
  variant: "inline" | "fullscreen";
  testID?: string;
  googleMapsApiKey?: string;
}
