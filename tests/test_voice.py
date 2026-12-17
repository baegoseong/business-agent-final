"""펫의 말투: 조언하지 않고, 느낌표를 쓰지 않고, 짧게 말한다.

펫은 본 것과 자기 몸 상태만 말한다. 예: "나 잠깐 누울래. 이불이 부르네."
"""

import re
import unittest
from pathlib import Path

from pet import judgement, reaction

ADVICE = ("하세요", "해요", "해 봐", "해봐", "해 보자", "는 건 어때", "괜찮아", "힘내", "해야")
ROOT = Path(__file__).resolve().parent.parent


def pet_lines():
    """서버와 화면에 적어 둔 펫의 대사."""
    lines = []
    lines += reaction.FOLLOW_SPEECH.values()
    lines += reaction.DEMO_SPEECH.values()
    lines += reaction.FELT.values()
    lines += [reaction.COMPARE_SPEECH, reaction.STILL_SPEECH, reaction.OPEN_SPEECH]
    lines += judgement.COMFORT_PLAN.values()
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    block = app[app.index("const FEELING_LINES"):app.index("};", app.index("const FEELING_LINES"))]
    lines += re.findall(r':\s*"([^"]+)"', block)
    lines += re.findall(r'say\("([^"]+)"\)', app)
    lines += re.findall(r'say\(`([^`]+)`\)', app)
    return lines


class PetVoiceTest(unittest.TestCase):
    def test_lines_are_found(self):
        self.assertGreater(len(pet_lines()), 40)

    def test_no_advice(self):
        for line in pet_lines():
            for word in ADVICE:
                self.assertNotIn(word, line, line)

    def test_no_exclamation(self):
        for line in pet_lines():
            self.assertNotIn("!", line, line)

    def test_at_most_two_sentences(self):
        for line in pet_lines():
            sentences = [s for s in re.split(r"[.?…]+", line) if s.strip()]
            self.assertLessEqual(len(sentences), 2, line)

    def test_speech_bubbles_are_short(self):
        bubbles = [*reaction.FOLLOW_SPEECH.values(), *reaction.DEMO_SPEECH.values(), *reaction.FELT.values(),
                   reaction.COMPARE_SPEECH, reaction.STILL_SPEECH, reaction.OPEN_SPEECH]
        for line in bubbles:
            self.assertLessEqual(len(line), 30, line)


if __name__ == "__main__":
    unittest.main()
