import textwrap
import re
from pathlib import Path
from typing import Any


def _srt_time(seconds: float) -> str:
    milliseconds = int(round(max(0.0, seconds) * 1000))
    hours, rest = divmod(milliseconds, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _ass_time(seconds: float) -> str:
    centiseconds = int(round(max(0.0, seconds) * 100))
    hours, rest = divmod(centiseconds, 360_000)
    minutes, rest = divmod(rest, 6_000)
    secs, cents = divmod(rest, 100)
    return f"{hours:d}:{minutes:02d}:{secs:02d}.{cents:02d}"


def group_words(
    words: list[dict[str, Any]],
    max_chars: int = 30,
    max_duration: float = 3.2,
) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []

    def flush() -> None:
        if not current:
            return
        text = " ".join(word["word"].strip() for word in current).strip()
        if text:
            chunks.append(
                {
                    "start": float(current[0]["start"]),
                    "end": float(current[-1]["end"]),
                    "text": text,
                }
            )
        current.clear()

    for word in words:
        if "start" not in word or "end" not in word:
            continue
        candidate = " ".join([*(w["word"].strip() for w in current), word["word"].strip()])
        too_long = len(candidate) > max_chars and current
        too_slow = current and (float(word["end"]) - float(current[0]["start"])) > max_duration
        pause=current and float(word['start'])-float(current[-1]['end'])>.45
        sentence=current and bool(re.search(r'[.!?…][»”"\')\]]*$',current[-1]['word'].strip()))
        if too_long or too_slow or pause or sentence:
            flush()
        current.append(word)
    flush()
    return chunks


def from_transcript(transcript: dict[str, Any], max_chars: int = 30) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    for segment in transcript.get("segments", []):
        words = segment.get("words") or []
        if words:
            chunks.extend(group_words(words, max_chars=max_chars))
        elif segment.get("text"):
            chunks.append(
                {
                    "start": float(segment["start"]),
                    "end": float(segment["end"]),
                    "text": segment["text"],
                }
            )
    return chunks


def write_srt(chunks: list[dict[str, Any]], path: Path, max_line_chars: int = 36) -> Path:
    lines: list[str] = []
    for index, chunk in enumerate(chunks, start=1):
        wrapped = textwrap.wrap(chunk["text"], width=max_line_chars) or [chunk["text"]]
        lines.append(str(index))
        lines.append(f"{_srt_time(chunk['start'])} --> {_srt_time(chunk['end'])}")
        lines.extend(wrapped)
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def narration_chunks(text: str, start: float, duration: float, max_chars: int = 34) -> list[dict[str, Any]]:
    """Short captions with estimated timing within each measured voice segment."""
    tokens=text.split();total=sum(len(t) for t in tokens);words=[];cursor=start
    for token in tokens:
        end=cursor+duration*len(token)/max(1,total)
        words.append({'word':token,'start':cursor,'end':end});cursor=end
    return group_words(words,max_chars=max_chars)


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{font_size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,{outline},{shadow},2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("{", "(")
        .replace("}", ")")
        .replace("\n", "\\N")
    )


def write_ass(
    chunks: list[dict[str, Any]],
    path: Path,
    *,
    font: str = "Arial",
    font_size: int = 72,
    outline: int = 4,
    shadow: int = 2,
    margin_v: int = 300,
    highlight_words: bool = False,
    title: str | None = None,
    width: int = 1080,
    height: int = 1920,
) -> Path:
    lines = [
        ASS_HEADER.format(
            font=font,
            font_size=font_size,
            outline=outline,
            shadow=shadow,
            margin_v=margin_v,
            width=width,height=height,
        )
    ]
    if title and chunks:
        style=f"Style: PromoTitle,Arial,{max(1,round(82*height/1920))},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,4,2,8,70,70,{round(240*height/1920)},1\n\n[Events]"
        lines[0] = lines[0].replace("[Events]",style)
        caption = _escape("\n".join(textwrap.wrap(title, width=24)))
        end = max(chunk["end"] for chunk in chunks)
        ranges = [(0, min(3, end))]
        if end > 6:
            ranges.append((end - 3, end))
        for start, finish in ranges:
            lines.append(f"Dialogue: 1,{_ass_time(start)},{_ass_time(finish)},PromoTitle,,0,0,0,,{caption}")
    for chunk in chunks:
        text = _escape(chunk["text"])
        if highlight_words:
            words = text.split(" ")
            if words:
                words[-1] = r"{\c&H00FFFF&}" + words[-1]
                text = " ".join(words)
        lines.append(
            "Dialogue: 0,{start},{end},Default,,0,0,0,,{text}".format(
                start=_ass_time(chunk["start"]),
                end=_ass_time(chunk["end"]),
                text=text,
            )
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
