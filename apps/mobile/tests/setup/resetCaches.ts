import { clearPoiCatalogCache } from "../../src/api/client/poiCatalogCache";

// Module-level caches must not leak fixtures from one test into the next.
beforeEach(() => clearPoiCatalogCache());
