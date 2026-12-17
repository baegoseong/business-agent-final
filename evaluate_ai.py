"""실제 AI로 요구사항 21·23·42번을 잰다. .env의 키와 인터넷이 필요하다.

    python3 evaluate_ai.py extraction
    python3 evaluate_ai.py pets
    python3 evaluate_ai.py mirror
"""

from __future__ import annotations

import json
import os
import sys

from pet.ai_client import make_ai
from pet.env import load_env
from pet.evaluation import run_mirror, run_pets, score_extraction

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FIXTURES = {
    "extraction": os.path.join(BASE_DIR, "tests", "fixtures", "extraction_cases.json"),
    "pets": os.path.join(BASE_DIR, "tests", "fixtures", "pet_pairs.json"),
    "mirror": os.path.join(BASE_DIR, "tests", "fixtures", "mirror_cases.json"),
}


def _verdict(passed: bool) -> str:
    return "합격" if passed else "불합격"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in FIXTURES:
        print("사용법: python3 evaluate_ai.py extraction | pets | mirror", file=sys.stderr)
        return 2

    ai = make_ai(load_env(os.path.join(BASE_DIR, ".env")))
    if ai is None:
        print(".env에 OPENROUTER_API_KEY와 OPENROUTER_MODEL을 적어 주세요.", file=sys.stderr)
        return 1

    with open(FIXTURES[args[0]], encoding="utf-8") as stream:
        data = json.load(stream)

    if args[0] == "extraction":
        result = score_extraction(data, ai)
        print(f"{result['correct']}/{result['total']} {_verdict(result['passed'])}")
        return 0 if result["passed"] else 1

    if args[0] == "mirror":
        rows = run_mirror(data, ai)
        for number, row in enumerate(rows, 1):
            print(f"{number}. {row['diary']}")
            if row["failed"]:
                print("   AI가 답하지 않았어요.")
                continue
            reading, title = row["reading"], row["reading"]["title"] or {}
            marks = " ".join(f"{name}{'○' if row[key] else '×'}" for name, key in
                             (("마음", "heart_ok"), ("제목", "title_ok"), ("속말", "inner_ok")))
            print(f"   마음: {reading['heart']}  [{marks}]")
            print(f"   제목: {title.get('when')} / {title.get('me')}")
            print(f"   속말: {reading['inner']}")
        good = sum(not r["failed"] and r["heart_ok"] and r["title_ok"] and r["inner_ok"] for r in rows)
        print(f"규칙을 모두 지킨 일기 {good}/{len(rows)}. 문장이 어색한지는 직접 읽고 판단해 주세요.")
        return 0

    results = run_pets(data, ai)
    for name, result in results.items():
        print(f"{name}: {result['matched']}/{result['total']} {_verdict(result['passed'])}")
    return 0 if all(result["passed"] for result in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
