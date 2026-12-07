import io
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import yaml

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

VALID_STATUSES = {"candidate", "needs_review", "approved", "rejected"}
VALID_DATA_TYPES = {
    "poi_info",
    "opening_hours",
    "ticket_price",
    "culture_history",
    "emergency_hotline",
    "hazard_restriction",
}
DATE_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_inventory(file_path: Path) -> list[str]:
    errors = []

    if not file_path.exists():
        return [f"File không tồn tại: {file_path}"]

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except Exception as e:
        return [f"Lỗi cú pháp YAML: {e}"]

    if not isinstance(data, dict) or "sources" not in data:
        return ["File inventory phải chứa root key 'sources' dạng danh sách."]

    sources = data.get("sources", [])
    if not isinstance(sources, list):
        return ["Trường 'sources' phải là một danh sách."]

    seen_urls: dict[str, str] = {}
    seen_ids: set[str] = set()

    for idx, item in enumerate(sources, start=1):
        prefix = f"Nguồn #{idx}"

        source_id = item.get("source_id")
        if not source_id:
            errors.append(f"{prefix}: Thiếu 'source_id'.")
        elif source_id in seen_ids:
            errors.append(f"{prefix}: Trùng 'source_id' [{source_id}].")
        else:
            seen_ids.add(source_id)
            prefix = f"Nguồn [{source_id}]"

        url = item.get("url")
        if not url:
            errors.append(f"{prefix}: Thiếu 'url'.")
        else:
            parsed_url = urlsplit(url.strip())
            clean_url = urlunsplit(parsed_url._replace(path=parsed_url.path.rstrip("/")))
            if clean_url in seen_urls:
                errors.append(f"{prefix}: Trùng lặp URL với nguồn [{seen_urls[clean_url]}]: {url}")
            else:
                seen_urls[clean_url] = source_id

        if not item.get("publisher"):
            errors.append(f"{prefix}: Thiếu thông tin 'publisher'.")

        license_val = item.get("license")
        if not license_val or str(license_val).strip() == "":
            errors.append(f"{prefix}: Thiếu giấy phép 'license'.")

        retrieved_at = str(item.get("retrieved_at", ""))
        if not DATE_REGEX.match(retrieved_at):
            errors.append(
                f"{prefix}: 'retrieved_at' phải có dạng YYYY-MM-DD (nhận được: '{retrieved_at}')."
            )

        if not item.get("collector"):
            errors.append(f"{prefix}: Thiếu người thu thập 'collector'.")

        status = item.get("status")
        if status not in VALID_STATUSES:
            errors.append(
                f"{prefix}: 'status' không hợp lệ: '{status}'. Hợp lệ gồm: {VALID_STATUSES}."
            )
        elif status in {"approved", "rejected"}:
            if not item.get("reviewer"):
                errors.append(
                    f"{prefix}: Nguồn ở trạng thái '{status}' bắt buộc phải có 'reviewer'."
                )
            if status == "rejected" and not item.get("rejection_reason"):
                errors.append(f"{prefix}: Nguồn bị 'rejected' phải ghi rõ 'rejection_reason'.")

        data_type = item.get("data_type")
        if data_type not in VALID_DATA_TYPES:
            errors.append(
                f"{prefix}: 'data_type' '{data_type}' không hợp lệ. Chọn từ: {VALID_DATA_TYPES}."
            )

        extracted = item.get("extracted_fields")
        if status == "approved" and (not isinstance(extracted, list) or len(extracted) == 0):
            errors.append(
                f"{prefix}: Nguồn 'approved' phải liệt kê cụ thể các trường được trích xuất trong 'extracted_fields'."
            )

    return errors


def main():
    root_dir = Path(__file__).resolve().parents[1]
    inventory_path = root_dir / "data" / "sources" / "inventory.yaml"

    errors = validate_inventory(inventory_path)

    if errors:
        for err in errors:
            print(f"- {err}")
        sys.exit(1)
    else:
        print("VALID")
        sys.exit(0)


if __name__ == "__main__":
    main()
