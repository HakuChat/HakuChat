"""Interview transcript checks: Whisper speed on a real recording and the answer splitter.

Run with the project's Python:  .venv\\Scripts\\python.exe -m unittest tests.test_transcript -v
Speed test uses a spoken English question in tests/question.wav or $HARU_TEST_WAV (skipped if missing).
"""
import os
from pathlib import Path
import sys
import time
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402

WAV = Path(os.getenv("HARU_TEST_WAV", Path(__file__).resolve().parent / "question.wav"))


def load():
    with wave.open(str(WAV)) as w:
        return w.readframes(w.getnframes()), w.getframerate()


class SegmenterTest(unittest.TestCase):
    def test_finish_returns_final_answer_once_without_trailing_silence(self):
        seg = server.AnswerSegmenter(24000)
        speech = b"\x00\x20" * 16800
        self.assertIsNone(seg.feed(speech))
        self.assertEqual(seg.finish(), speech)
        self.assertIsNone(seg.finish())

    def test_one_answer_after_a_pause_and_none_for_silence(self):
        rate = 24000
        loud = (b"\x00\x20" * 2048)  # constant tone well above the threshold
        quiet = bytes(4096)
        seg = server.AnswerSegmenter(rate)
        found = [seg.feed(c) for c in [quiet] * 5 + [loud] * 12 + [quiet] * 15]
        answers = [f for f in found if f]
        self.assertEqual(len(answers), 1)
        seg2 = server.AnswerSegmenter(rate)
        self.assertFalse(any(seg2.feed(quiet) for _ in range(40)))   # silence never becomes an answer

    def test_a_cough_is_too_short_to_count(self):
        seg = server.AnswerSegmenter(24000)
        found = [seg.feed(c) for c in [b"\x00\x20" * 2048] * 2 + [bytes(4096)] * 15]
        self.assertFalse(any(found))


@unittest.skipUnless(WAV.exists(), "test recording missing")
class WhisperTest(unittest.TestCase):
    def test_transcribes_the_test_question_fast_enough_on_cpu(self):
        pcm, rate = load()
        server.stt_model()
        start = time.perf_counter()
        text = server.transcribe(pcm, rate).lower()
        took = time.perf_counter() - start
        print(f"\n  {len(pcm) / 2 / rate:.1f}s of speech -> {took:.2f}s on CPU: {text!r}")
        self.assertIn("dinner", text)
        self.assertLess(took, 8.0)   # well under the length of the answer itself

    def test_splitter_finds_the_whole_question_as_one_answer(self):
        pcm, rate = load()
        seg = server.AnswerSegmenter(rate)
        data = bytes(int(0.5 * rate) * 2) + pcm + bytes(int(1.5 * rate) * 2)
        answers = [a for a in (seg.feed(data[i:i + 4096]) for i in range(0, len(data), 4096)) if a]
        self.assertGreaterEqual(len(answers), 1)
        joined = " ".join(server.transcribe(a, rate) for a in answers).lower()
        self.assertIn("dinner", joined)


if __name__ == "__main__":
    unittest.main()
