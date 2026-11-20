import { useEffect, useState } from "react";


import type { DestinationCatalog } from "../../../api/client/tourGuideApi";
import { useAuth } from "../../auth/AuthContext";
import { CreateTripScreen } from "./CreateTripScreen";
import { useDestinationCovers } from "../../../components/trip/useDestinationCovers";

type Props = Omit<React.ComponentProps<typeof CreateTripScreen>, "catalog" | "catalogState" | "onRetryCatalog">;

export function TripCatalogScreen(props: Props) {
  const { api } = useAuth();
  const [catalog, setCatalog] = useState<DestinationCatalog["items"]>([]);
  const [state, setState] = useState<"loading" | "ready" | "unavailable">("loading");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setState("loading");
    api.getDestinations().then((result) => {
      if (active) { setCatalog(result.items); setState("ready"); }
    }).catch(() => { if (active) setState("unavailable"); });
    return () => { active = false; };
  }, [api, attempt]);
  const covers = useDestinationCovers(api, catalog.map((item) => item.destination_id));
  return <CreateTripScreen {...props} catalog={catalog} covers={covers} catalogState={state} onRetryCatalog={() => setAttempt((value) => value + 1)} />;
}
