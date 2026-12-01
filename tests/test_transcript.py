"""Interview transcript checks: Whisper speed on a real recording and the answer splitter.

Run with the project's Python:  .venv\\Scripts\\python.exe -m unittest tests.test_transcript -v

The Whisper tests need a spoken English recording in tests/question.wav or
$HARU_TEST_WAV, and skip without it. The file cannot be committed (*.wav is
gitignored, deliberately — recordings are personal). To get a real speech sample
for a transcription assertion, fetch samples/jfk.wav from whisper.cpp
(https://github.com/ggerganov/whisper.cpp, MIT licence; the recording is
public-domain JFK inaugural-address audio) and point HARU_TEST_WAV at it. Note
it does not contain the word "dinner", so the word assertion in WhisperTest only
passes with the original question recording — a spoken question about dinner.
jfk.wav is still good for the speed check and the splitter test if you relax the
word assertion. The synthetic sine tone below (SyntheticFixtureTest) is plumbing
only: it proves the WAV reading and segmenter handle real audio bytes, but a tone
has no words, so never assert Whisper output from it.
"""
import array
import contextlib
import io
import math
import os
from pathlib import Path
import sys
import time
import unittest
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402

# Real spoken recording for the Whisper tests below (skipped when absent; *.wav is
# gitignored, so the file can never be committed — see the module docstring).
WAV = Path(os.getenv("HARU_TEST_WAV", Path(__file__).resolve().parent / "question.wav"))


def synthetic_tone_wav(seconds=2.0, freq=440.0, rate=16000, amplitude=12000):
    """A small sine-tone WAV in memory (stdlib wave + math only, no file written).

    Plumbing only: it proves the WAV reading and segmenter paths handle real audio
    bytes, but a tone contains no words — never assert Whisper output from it.
    """
    frames = b"".join(
        int(amplitude * math.sin(2 * math.pi * freq * i / rate)).to_bytes(2, "little", signed=True)
        for i in range(int(seconds * rate)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


def read_wav_bytes(data):
    with wave.open(io.BytesIO(data)) as w:
        return w.readframes(w.getnframes()), w.getframerate()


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

    def test_pause_boundary_splits_only_once_quiet_reaches_0_9s(self):
        rate = 24000
        seg = server.AnswerSegmenter(rate)
        loud = b"\x00\x20" * 2048  # 0.085 s of speech per chunk
        quiet = bytes(4096)        # 0.085 s of quiet per chunk
        for _ in range(12):
            self.assertIsNone(seg.feed(loud))
        for _ in range(10):  # 0.85 s of quiet: under the 0.9 s pause, no answer yet
            self.assertIsNone(seg.feed(quiet))
        self.assertIsNotNone(seg.feed(quiet))  # 0.94 s of quiet: the answer ends here

    def test_max_len_cuts_a_long_answer_without_a_pause(self):
        seg = server.AnswerSegmenter(24000, max_len=1.0)
        loud = b"\x00\x20" * 2048
        found = [seg.feed(loud) for _ in range(20)]  # 1.7 s of unbroken speech
        self.assertTrue(any(found), "the 45 s default is a safety valve, not a wait-for-silence")

    def test_segment_log_reports_boundaries_to_stderr_only(self):
        old = server.SEGMENT_LOG
        server.SEGMENT_LOG = True
        try:
            seg = server.AnswerSegmenter(24000)
            loud = b"\x00\x20" * 2048
            quiet = bytes(4096)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                for _ in range(12):
                    seg.feed(loud)
                for _ in range(11):
                    seg.feed(quiet)
            self.assertIn("[segment] answer:", err.getvalue())
        finally:
            server.SEGMENT_LOG = old


class SyntheticFixtureTest(unittest.TestCase):
    """The tone fixture exercises the WAV + segmenter plumbing with no model and no file."""

    def test_synthetic_tone_wav_has_the_expected_shape(self):
        data = synthetic_tone_wav()
        with wave.open(io.BytesIO(data)) as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, 16000))
            self.assertEqual(w.getnframes(), 32000)  # 2.0 s
            pcm = w.readframes(w.getnframes())
        samples = array.array("h", pcm)
        self.assertGreater(max(samples), 10000)
        self.assertLess(min(samples), -10000)

    def test_synthetic_tone_is_one_answer(self):
        pcm, rate = read_wav_bytes(synthetic_tone_wav())
        seg = server.AnswerSegmenter(rate)
        answers = [a for a in (seg.feed(pcm[i:i + 4096]) for i in range(0, len(pcm), 4096)) if a]
        answers.append(seg.finish())  # trailing tone ends without a pause; finish() returns it
        answers = [a for a in answers if a]
        self.assertEqual(len(answers), 1)
        self.assertGreaterEqual(len(answers[0]) / 2 / rate, 1.9)  # ~the whole 2 s tone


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
