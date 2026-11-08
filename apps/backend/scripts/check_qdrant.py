import logging
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.tools.qdrant import check_qdrant_connection

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("qdrant_check")


def main() -> int:
    """CLI script to verify Qdrant Cloud connection without exposing secrets."""
    ok, message = check_qdrant_connection()
    if ok:
        logger.info("Qdrant health check PASSED: %s", message)
        return 0
    else:
        logger.error("Qdrant health check FAILED: %s", message)
        return 1


if __name__ == "__main__":
    sys.exit(main())
