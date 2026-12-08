"""Regenerate the controlled UC-06 report and structural trace from one verified run."""

import asyncio
import json

from tests.test_uc06_evidence import ROOT, UC06EvidenceTests


async def main() -> None:
    harness = UC06EvidenceTests()
    try:
        report, trace = await harness.collect_controlled_evidence()
    finally:
        harness.doCleanups()

    (ROOT / "docs/reports/PS3.1.3-uc06-evidence.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (ROOT / "docs/traces/PS3.1.3-uc06-controlled.jsonl").write_text(
        "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in trace), encoding="utf-8"
    )


if __name__ == "__main__":
    asyncio.run(main())
