# Architecture Decision Records (ADRs)

| Date/ID | Title | Status | Summary |
| --- | --- | --- | --- |
| 2026-12-15 | [Standardized Chat Tong Approval Staging and Read-Only Trip Lookup](20261215-chat-tong-approval-staging-and-trip-lookup.md) | Accepted | Preview-only create/adjust and memory writes stage in RAM until explicit confirm, with owner-scoped trip lookup and server-bound trip selection. |
| 2026-12-14 | [Unpinned Chatbot Tools and Top-Layer Assistant Chat Integration](20261214-unpinned-chatbot-tools-and-assistant-integration.md) | Accepted | Chat tong runs unpinned but every tool call resolves one validated destination or owner-verified trip before touching skills, RAG or trace. |
| 2026-12-14 | [Hybrid Chatbot Bottom-Layer Skills, Tools, and Tool-Calling Model Provider](20261214-hybrid-chatbot-skills-tools.md) | Superseded | Destination-pinned chatbot tools, declarative skills, and governed tool-calling models reuse the existing planning and narration workflows. |
| 2026-12-05 | [Non-Blocking Multi-Agent Background Planning in General Chat](20261205-bg-multi-agent-chat-planning.md) | Accepted | Approval releases the composer; background jobs run by destination lane and deliver results to the same conversation. |
| 2026-11-20 | [Structured Lodging Lifecycle](20261120-planner-lodging-lifecycle.md) | Accepted | Catalog-backed lodging preferences and slot roles, deterministic lifecycle validation, accommodation locking and clarification before async planning. |
| 2026-11-13 | [Planning Map, Routing, Weather & Real-Time AI Progress Architecture](20261113-planning-map-weather-progress.md) | Accepted (amended) | Keyless Leaflet + OSM, optional Google Maps JS; server routing with ORS/matrix fallback; Open-Meteo `DayWeatherDTO` and async itinerary run polling. |
| 2026-11-15 | [AI Planner Refactor with User Memory, Rich 2026.11.14 Dataset, and Agentic Plan Adjustment Contracts](20261115-planner-agent-refactor.md) | Accepted | Read-only memory/trip/candidate-validation tools, declarative `itinerary-adjustment` skill, `add_slot`/`remove_slot`, `completed-slots` locking, and scoped replanning. |
