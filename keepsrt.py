"""Retime external SRT subtitles for a sequence of kept video segments."""
from __future__ import annotations

import argparse
import bisect
import csv
import errno
import os
import re
import shutil
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

__version__ = "0.1.0"

STAMP = r"([0-9]{2,}):([0-5][0-9]):([0-5][0-9])[,.]([0-9]{3})"
TIMING = re.compile(rf"^{STAMP}[ \t]*-->[ \t]*{STAMP}([ \t]+.*)?$")
SECONDS = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


@dataclass(frozen=True)
class Cue:
    start: int
    end: int
    settings: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class Segment:
    start: Fraction  # exact milliseconds
    end: Fraction


def to_ms(parts: tuple[str, ...]) -> int:
    hours, minutes, seconds, millis = map(int, parts)
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis


def stamp(millis: int) -> str:
    seconds, frac = divmod(millis, 1000)
    minutes, sec = divmod(seconds, 60)
    hours, minute = divmod(minutes, 60)
    return f"{hours:02d}:{minute:02d}:{sec:02d},{frac:03d}"


def parse_block(block: list[str], line_number: int) -> Cue:
    timing_index = 1 if re.fullmatch(r"[0-9]+", block[0].strip()) else 0
    timing = block[timing_index].strip() if timing_index < len(block) else ""
    match = TIMING.fullmatch(timing)
    if match is None:
        raise ValueError(f"SRT {line_number + timing_index} 行目の時刻を読み取れません")
    fields = match.groups()
    start, end = to_ms(fields[:4]), to_ms(fields[4:8])
    if end <= start:
        raise ValueError(f"SRT {line_number} 行目の終了は開始より後にしてください")
    lines = tuple(block[timing_index + 1:])
    if not lines:
        raise ValueError(f"SRT {line_number} 行目の字幕本文が空です")
    return Cue(start, end, fields[8] or "", lines)


def load_cues(path: Path, encoding: str) -> list[Cue]:
    cues = []
    block = []
    start_line = 1
    with path.open(encoding=encoding) as source:
        for number, line in enumerate(source, 1):
            line = line.rstrip("\n")
            if line.strip(" \t"):
                if not block:
                    start_line = number
                block.append(line)
            elif block:
                cues.append(parse_block(block, start_line))
                block = []
    if block:
        cues.append(parse_block(block, start_line))
    return cues


def read_segments(path: Path) -> tuple[list[Segment], int]:
    segments = []
    markers = 0
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        try:
            for row in reader:
                if not row:
                    continue
                if len(row) < 2:
                    raise ValueError(f"CSV {reader.line_num} 行目に開始秒と終了秒が必要です")
                start_text, end_text = (item.strip() for item in row[:2])
                start_text = start_text or "0"
                if not SECONDS.fullmatch(start_text) or (end_text and not SECONDS.fullmatch(end_text)):
                    raise ValueError(f"CSV {reader.line_num} 行目にはヘッダーなしの十進秒を指定してください")
                if not end_text:  # LosslessCut markers have no duration.
                    markers += 1
                    continue
                start, end = Fraction(start_text) * 1000, Fraction(end_text) * 1000
                if end <= start:
                    raise ValueError(f"CSV {reader.line_num} 行目の終了は開始より後にしてください")
                segments.append(Segment(start, end))
        except csv.Error as exc:
            raise ValueError(f"CSV {reader.line_num} 行目を読み取れません（{exc}）") from exc
    if not segments:
        raise ValueError("CSV に終了時刻のある保持区間がありません")
    return segments, markers


def round_ms(time: Fraction) -> int:
    # All projected times are non-negative. Round half up only at SRT output.
    return (2 * time.numerator + time.denominator) // (2 * time.denominator)


def project(cues: list[Cue], segments: list[Segment]) -> tuple[list[Cue], int, int]:
    ordered = sorted(cues, key=lambda cue: cue.start)
    starts = [cue.start for cue in ordered]
    max_ends = []
    latest = 0
    for cue in ordered:
        latest = max(latest, cue.end)
        max_ends.append(latest)

    result = []
    retained = set()
    offset = Fraction(0)
    for segment in segments:
        first = bisect.bisect_right(max_ends, segment.start)
        stop = bisect.bisect_left(starts, segment.end)
        for index in range(first, stop):
            cue = ordered[index]
            left = max(cue.start, segment.start)
            right = min(cue.end, segment.end)
            if left >= right:
                continue
            start = round_ms(offset + left - segment.start)
            end = round_ms(offset + right - segment.start)
            if start < end:
                result.append(Cue(start, end, cue.settings, cue.lines))
                retained.add(index)
        offset += segment.end - segment.start
    return result, len(ordered) - len(retained), round_ms(offset)


def publish_posix(temporary: str, path: Path) -> None:
    try:
        os.link(temporary, path)
        return
    except OSError as exc:
        if exc.errno not in (errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS):
            raise
    # FAT and some network shares cannot hard-link. Keep exclusive creation
    # even there, and remove our own partial copy if the write fails.
    with open(temporary, "rb") as source:
        target = path.open("xb")
        identity = os.fstat(target.fileno())
        try:
            with target:
                shutil.copyfileobj(source, target, length=1024 * 1024)
        except BaseException:
            try:
                if os.path.samestat(identity, path.lstat()):
                    path.unlink()
            except FileNotFoundError:
                pass
            raise


@contextmanager
def new_output(path: Path, **options):
    """Publish a completed sibling file only if the destination is still unused."""
    if os.path.lexists(path):
        raise FileExistsError(f"出力先は既に存在します（{path}）")
    temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".keepsrt-", delete=False, **options)
    try:
        with temp:
            yield temp
        if os.name == "nt":
            os.rename(temp.name, path)  # Windows rename fails if a destination exists.
        else:
            publish_posix(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def main(argv=None) -> int:
    if getattr(sys.stdout, "errors", None) == "strict" and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description="保持区間の順番に外部SRT字幕を切り詰め、結合後の時刻に合わせます。")
    parser.add_argument("subtitles", type=Path, help="元動画の SRT")
    parser.add_argument("segments", type=Path, help="保持区間 CSV（ヘッダーなし、開始秒,終了秒,ラベル）")
    parser.add_argument("-o", "--output", type=Path, help="新規 SRT の保存先。省略するとプレビュー")
    parser.add_argument("--encoding", choices=("utf-8-sig", "cp932", "utf-16"), default="utf-8-sig",
                        help="入力 SRT の文字コード（既定 UTF-8、BOM 対応）")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    try:
        cues = load_cues(args.subtitles, args.encoding)
        segments, markers = read_segments(args.segments)
        result, removed, duration = project(cues, segments)
        print(f"保持区間 {len(segments)} / マーカー {markers} / 完成尺 {stamp(duration)}")
        print(f"元字幕 {len(cues)} / 採用部分のない元字幕 {removed} / 出力字幕 {len(result)}")
        if args.output is None:
            for cue in result[:3]:
                print(f"  {stamp(cue.start)} --> {stamp(cue.end)}  {cue.lines[0]}")
        else:
            with new_output(args.output, mode="w", encoding="utf-8", newline="\n") as output:
                for index, cue in enumerate(result, 1):
                    if index > 1:
                        print(file=output)
                    print(index, file=output)
                    print(f"{stamp(cue.start)} --> {stamp(cue.end)}{cue.settings}", file=output)
                    print(*cue.lines, sep="\n", file=output)
            print(f"保存しました（{args.output}）")
        return 0
    except (OSError, ValueError) as exc:
        print(f"keepsrt: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
