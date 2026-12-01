import io
import random
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path

import keepsrt

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class SubtitleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.captions = self.root / "字幕.srt"
        self.segments = self.root / "keep.csv"
        self.output = self.root / "編集後.srt"
        self.captions.write_bytes((EXAMPLES / "recording.srt").read_bytes())
        self.segments.write_bytes((EXAMPLES / "keep.csv").read_bytes())

    def cli(self, *extra):
        self.log, self.err = io.StringIO(), io.StringIO()
        with redirect_stdout(self.log), redirect_stderr(self.err):
            return keepsrt.main([str(self.captions), str(self.segments), *map(str, extra)])

    def test_published_example_and_input_preservation(self):
        original = self.captions.read_bytes()
        self.assertEqual(self.cli("-o", self.output), 0)
        expected = keepsrt.load_cues(EXAMPLES / "expected.srt", "utf-8")
        self.assertEqual(keepsrt.load_cues(self.output, "utf-8"), expected)
        self.assertEqual(self.output.read_bytes().decode().splitlines()[0], "1")
        self.assertEqual(self.captions.read_bytes(), original)

    def test_preview_shows_counts_without_output(self):
        self.assertEqual(self.cli(), 0)
        self.assertIn("マーカー 1", self.log.getvalue())
        self.assertIn("採用部分のない元字幕 1", self.log.getvalue())
        self.assertEqual(set(self.root.iterdir()), {self.captions, self.segments})

    def test_half_open_contacts_and_empty_result(self):
        self.segments.write_text("1.5,2,label\n", encoding="utf-8")
        self.assertEqual(self.cli("-o", self.output), 0)
        self.assertEqual(self.output.read_bytes(), b"")

    def test_bom_crlf_multiline_styles_and_position(self):
        self.captions.write_bytes(("\ufeff8\r\n00:00:02.001 --> 00:00:03.002 X1:10 Y1:20\r\n"
                                   "<i>せりふ</i>\r\n  次の行  \r\n").encode())
        self.segments.write_bytes(b"\xef\xbb\xbf,4,label\r\n")
        self.assertEqual(self.cli("-o", self.output), 0)
        output = self.output.read_text(encoding="utf-8")
        self.assertIn("00:00:02,001 --> 00:00:03,002 X1:10 Y1:20", output)
        self.assertIn("<i>せりふ</i>\n  次の行  \n", output)

    def test_unsorted_overlapping_cues_repeated_segments(self):
        self.segments.write_text("9,10,last\n0,1,first\n9,10,again\n", encoding="utf-8")
        self.captions.write_text("00:00:09,000 --> 00:00:10,000\nshort\n\n"
                                 "00:00:00,000 --> 00:00:11,000\nlong\n", encoding="utf-8")
        self.assertEqual(self.cli("-o", self.output), 0)
        cues = keepsrt.load_cues(self.output, "utf-8")
        self.assertEqual([cue.lines[0] for cue in cues], ["long", "short", "long", "long", "short"])
        self.assertEqual([cue.start for cue in cues], [0, 0, 1000, 2000, 2000])

    def test_offsets_accumulate_before_rounding(self):
        self.segments.write_text("0,0.0004\n" * 10 + "0,1\n", encoding="utf-8")
        self.captions.write_text("1\n00:00:00,000 --> 00:00:01,000\nx\n", encoding="utf-8")
        self.assertEqual(self.cli("-o", self.output), 0)
        cues = keepsrt.load_cues(self.output, "utf-8")
        self.assertEqual((cues[-1].start, cues[-1].end), (4, 1004))
        self.assertTrue(all(c.end > c.start for c in cues))
        self.assertEqual(keepsrt.round_ms(Fraction(1, 2)), 1)

    def test_invalid_segment_rows_publish_nothing(self):
        for text in ["", "4,,marker\n", "2,2,x\n", "3,2\n", "-1,2\n", "start,end\n", '0,2,"broken\n']:
            with self.subTest(text=text):
                self.segments.write_text(text, encoding="utf-8")
                self.assertEqual(self.cli("-o", self.output), 1)
                self.assertFalse(self.output.exists())

    def test_invalid_srt(self):
        for timing in ["00:00:00,000 --> 00:00:00,000", "00:61:00,000 --> 01:00:00,000", "garbage"]:
            with self.subTest(timing=timing):
                self.captions.write_text(f"1\n{timing}\nx\n", encoding="utf-8")
                self.assertEqual(self.cli("-o", self.output), 1)
                self.assertIn("SRT", self.err.getvalue())
                self.assertFalse(self.output.exists())

    def test_existing_output_and_input_alias_are_protected(self):
        self.output.write_bytes(b"original")
        self.assertEqual(self.cli("-o", self.output), 1)
        self.assertEqual(self.output.read_bytes(), b"original")
        before = self.captions.read_bytes()
        self.assertEqual(self.cli("-o", self.captions), 1)
        self.assertEqual(self.captions.read_bytes(), before)

    def test_legacy_encoding(self):
        self.captions.write_text("1\n00:00:01,000 --> 00:00:02,000\n字幕\n", encoding="cp932")
        self.assertEqual(self.cli("--encoding", "cp932", "-o", self.output), 0)
        self.assertIn("字幕", self.output.read_text(encoding="utf-8"))

    def test_projection_matches_exhaustive_intersections(self):
        rng = random.Random(17)
        cues = []
        for number in range(120):
            start = rng.randrange(8000)
            cues.append(keepsrt.Cue(start, start + rng.randrange(1, 1800), "", (str(number),)))
        segments = []
        for _ in range(45):
            start = rng.randrange(8000)
            segments.append(keepsrt.Segment(Fraction(start), Fraction(start + rng.randrange(1, 900))))
        expected = []
        offset = 0
        for seg in segments:
            for cue in sorted(cues, key=lambda item: item.start):
                a, b = max(cue.start, seg.start), min(cue.end, seg.end)
                if a < b:
                    expected.append((int(offset + a - seg.start), int(offset + b - seg.start), cue.lines))
            offset += seg.end - seg.start
        actual, _, duration = keepsrt.project(cues, segments)
        self.assertEqual([(c.start, c.end, c.lines) for c in actual], expected)
        self.assertEqual(duration, offset)


if __name__ == "__main__":
    unittest.main()
