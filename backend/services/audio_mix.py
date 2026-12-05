"""A shared, deterministic music envelope based on narration and source-audio ranges."""
def speech_ranges(document,duration,asset_duration):
    ranges=[];voice=document.narration
    if voice and not voice.muted and voice.volume>0:
        end=min(duration,voice.offset+min(voice.duration or duration,asset_duration(voice.asset_id)-voice.source_start))
        if document.captions:
            ranges.extend((max(voice.offset,c.start),min(end,c.end)) for c in document.captions if c.end>voice.offset and c.start<end)
        else:ranges.append((voice.offset,end))
    cursor=0
    for clip in document.clips:
        end=cursor+clip.end-clip.start
        if clip.source_volume>0:ranges.append((cursor,end))
        cursor=end
    merged=[]
    for start,end in sorted(ranges):
        if end<=start:continue
        if merged and start<=merged[-1][1]+.15:merged[-1]=(merged[-1][0],max(end,merged[-1][1]))
        else:merged.append((start,end))
    return merged


def duck_gain(time,ranges,level):
    result=1
    for start,end in ranges:
        if time<start-.08 or time>end+.28:continue
        gain=1-(1-level)*(time-start+.08)/.08 if time<start else level if time<=end else level+(1-level)*(time-end)/.28
        result=min(result,gain)
    return result


def duck_expression(ranges,level):
    expression='1'
    for start,end in ranges:
        part=f'if(lt(t,{start-.08}),1,if(lt(t,{start}),1-(1-{level})*(t-({start-.08}))/.08,if(lte(t,{end}),{level},if(lt(t,{end+.28}),{level}+(1-{level})*(t-{end})/.28,1))))'
        expression=f'min({expression},{part})'
    return expression
