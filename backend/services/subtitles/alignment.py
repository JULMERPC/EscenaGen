"""Align the supplied script to a continuous narration, keeping its spelling."""
from difflib import SequenceMatcher
import unicodedata

from .generator import group_words, narration_chunks


def _normal(word):
    return ''.join(c for c in unicodedata.normalize('NFKD', word.lower()) if c.isalnum())


def align_narration(segments, transcript: dict, duration: float):
    tokens = [word for segment in segments for word in segment.narration.split()]
    if not tokens or duration <= 0:
        raise ValueError('La narración o el guion están vacíos')
    heard = [word for segment in transcript.get('segments', []) for word in segment.get('words', [])
             if word.get('word', '').strip() and 'start' in word and 'end' in word]
    times = [None] * len(tokens)
    matcher = SequenceMatcher(None, [_normal(t) for t in tokens], [_normal(w['word']) for w in heard], autojunk=False)
    matched = 0
    for block in matcher.get_matching_blocks():
        for index in range(block.size):
            word = heard[block.b + index]
            times[block.a + index] = (float(word['start']), float(word['end']))
            matched += 1
    if matched / len(tokens) < .45:
        weights = [max(1, len(s.narration.split())) for s in segments]
        lengths = [duration * weight / sum(weights) for weight in weights]
        captions, cursor = [], 0.0
        for segment, length in zip(segments, lengths):
            captions.extend(narration_chunks(segment.narration, cursor, length))
            cursor += length
        return lengths, captions, 'estimated'
    pos = 0
    while pos < len(times):
        if times[pos] is not None:
            pos += 1
            continue
        end = pos
        while end < len(times) and times[end] is None:
            end += 1
        left = times[pos - 1][1] if pos else 0.0
        right = times[end][0] if end < len(times) else duration
        if right <= left:
            left = times[pos - 1][0] if pos else 0.0
        width = max(.01, right - left) / (end - pos)
        for index in range(pos, end):
            times[index] = (left + width * (index-pos), left + width * (index-pos+1))
        pos = end
    words, cursor = [], 0.0
    for token, (start, end) in zip(tokens, times):
        start = min(duration, max(cursor, start))
        end = min(duration, max(start, end))
        words.append({'word': token, 'start': start, 'end': end})
        cursor = end
    boundaries, offset = [0.0], 0
    for segment in segments[:-1]:
        offset += len(segment.narration.split())
        boundaries.append(max(boundaries[-1], min(duration, words[offset]['start'])))
    boundaries.append(duration)
    lengths = [b-a for a,b in zip(boundaries, boundaries[1:])]
    if any(length <= 0 for length in lengths):
        return align_narration(segments, {}, duration)
    captions=[];offset=0
    for index,segment in enumerate(segments):
        count=len(segment.narration.split())
        chunks=group_words(words[offset:offset+count],max_chars=34)
        if any(c['end']<=c['start'] for c in chunks):
            # Whisper can report an instantaneous final word. Keep all text
            # with estimated timing inside this measured segment instead.
            chunks=narration_chunks(segment.narration,boundaries[index],lengths[index])
        captions.extend(chunks);offset+=count
    return lengths, captions, 'word_alignment'
