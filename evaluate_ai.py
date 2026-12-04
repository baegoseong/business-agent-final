"""실제 AI로 요구사항 21·23번을 잰다. .env의 키와 인터넷이 필요하다.

    python3 evaluate_ai.py extraction
    python3 evaluate_ai.py pets
"""

from __future__ import annotations

import json
import os
import sys

from pet.ai_client import make_ai
from pet.env import load_env
from pet.evaluation import run_pets, score_extraction

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FIXTURES = {
    "extraction": os.path.join(BASE_DIR, "tests", "fixtures", "extraction_cases.json"),
    "pets": os.path.join(BASE_DIR, "tests", "fixtures", "pet_pairs.json"),
}


def _verdict(passed: bool) -> str:
    return "합격" if passed else "불합격"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in FIXTURES:
        print("사용법: python3 evaluate_ai.py extraction | pets", file=sys.stderr)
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

    results = run_pets(data, ai)
    for name, result in results.items():
        print(f"{name}: {result['matched']}/{result['total']} {_verdict(result['passed'])}")
    return 0 if all(result["passed"] for result in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
