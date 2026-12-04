""".env 파일 읽기."""

from __future__ import annotations


def load_env(path: str = ".env") -> dict[str, str]:
    """KEY=VALUE 줄을 읽는다. # 줄은 주석이고, 파일이 없으면 빈 dict."""
    try:
        with open(path, encoding="utf-8-sig") as stream:
            lines = stream.read().splitlines()
    except FileNotFoundError:
        return {}

    values: dict[str, str] = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            values[key] = value
    return values
