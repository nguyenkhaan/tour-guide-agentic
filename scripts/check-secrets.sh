#!/usr/bin/env bash

set -euo pipefail

repo_root="${1:-.}"
file_pattern='(^|/)\.env$|(^|/)(credentials?|service[-_]?account)(\.[^/]*)?$|(^|/)[^/]*\.(pem|key|p12|pfx)$'
secret_pattern="([[:alnum:]_]*API_KEY|[[:alnum:]_]*SECRET_KEY|[[:alnum:]_]*TOKEN)[[:space:]]*[:=][[:space:]]*(['\"][[:alnum:]][[:alnum:]_./+:-]{7,}['\"]|[[:alnum:]][[:alnum:]_-]{15,}[[:space:]]*$)"
private_key_pattern='-----BEGIN ([A-Z0-9 ]+ )?PRIVATE KEY-----'

if ! command -v rg >/dev/null 2>&1; then
    echo "Secret scan requires ripgrep (rg)." >&2
    exit 2
fi

if ! git -C "$repo_root" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Secret scan root must be a Git worktree." >&2
    exit 2
fi

mapfile -d '' files < <(
    git -C "$repo_root" ls-files --cached --others --exclude-standard -z
)

suspicious_names=()
mapfile -t suspicious_contents < <(
    git -C "$repo_root" grep --cached -I -l -i -E \
        -e "$secret_pattern" -e "$private_key_pattern" -- 2>/dev/null || true
)

for relative_path in "${files[@]}"; do
    file_path="$repo_root/$relative_path"
    [[ -f "$file_path" ]] || continue

    if [[ "$relative_path" =~ $file_pattern ]]; then
        suspicious_names+=("$relative_path")
    fi

    if rg -q -i -- "$secret_pattern" "$file_path" \
        || rg -q -- "$private_key_pattern" "$file_path"; then
        suspicious_contents+=("$relative_path")
    fi
done

if ((${#suspicious_names[@]} > 0 || ${#suspicious_contents[@]} > 0)); then
    echo "Secret scan failed."
    if ((${#suspicious_names[@]} > 0)); then
        printf "%s\n" "${suspicious_names[@]}" | sort -u | while IFS= read -r relative_path; do
            echo "Suspicious credential filename: $relative_path"
        done
    fi
    if ((${#suspicious_contents[@]} > 0)); then
        printf "%s\n" "${suspicious_contents[@]}" | sort -u | while IFS= read -r relative_path; do
            echo "Potential secret content: $relative_path"
        done
    fi
    exit 1
fi

echo "Secret scan passed."
