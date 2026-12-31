"""Create speech jobs from the clean scripts, with offsets back to the displayed text."""
import difflib
import json
from pathlib import Path
import re
import shutil
import sys

HERE = Path(__file__).resolve().parent
VIDEO = HERE.parent
ROOT = VIDEO/'out/vox'
TRIAL = VIDEO/'out/tts-trial'


def read(p):
    return json.loads(p.read_text('utf-8-sig'))


def clean(text):
    s = text.replace('〇','零').replace('arXiv','archive').replace('“','').replace('”','').strip()
    return re.sub(r'(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])', '', s)


def offsets(say, text):
    result = []
    for op,a,b,c,d in difflib.SequenceMatcher(None, say, text, autojunk=False).get_opcodes():
        for i in range(a,b):
            result.append(min(len(text)-1, c+(i-a)*max(d-c,0)//(b-a)))
    return result


def pieces(s):
    while len(s)>122:
        where = [m.end() for m in re.finditer(r'[。！？；，、：]',s) if 48<=m.end()<=108]
        k = where[-1] if where else 100
        while k<len(s) and s[k-1].isascii() and s[k].isascii() and s[k].isalpha():
            k+=1
        if not re.search(r'[\u4e00-\u9fffA-Za-z]',s[k:]):
            break
        yield s[:k].strip()
        s=s[k:].strip()
    yield s


def readings(name, plan, lines):
    """Substitute only in the named spoken line, after grouping and display alignment."""
    path=HERE/'readings.json'
    changes=read(path).get(name,{}) if path.is_file() else {}
    source={l['id']: l['text'] for l in lines}
    for key, edits in changes.items():
        parts=[p for g in plan for p in g if p['id']==key]
        for old, new in edits:
            matched=False
            for part in parts:
                say=clean(part['say']) if name!='ch37' else re.sub(
                    r'(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])','',part['say']
                ).replace('“','').replace('”','').strip()
                if old not in say:
                    continue
                matched=True
                if 'offsets' not in part:
                    # The chapter 37 trial supplied original text spans instead of offsets.
                    part['offsets']=[part['a']+i for i in offsets(say,source[key][part['a']:part['b']])]
                updated=say.replace(old,new)
                updated=re.sub(r'(?<=[\u4e00-\u9fff]) +(?=[\u4e00-\u9fff])','',updated).strip()
                if not updated or any(c.isdigit() for c in updated):
                    raise ValueError((name,key,updated))
                pos=part['offsets']
                part['offsets']=[pos[i] for i in offsets(updated,say)]
                part['say']=updated
            if not matched:
                raise ValueError(f'{name} {key}: absent phrase {old!r}')
    return bool(changes)


def prepare(name):
    dest=ROOT/name
    dest.mkdir(exist_ok=True,parents=True)
    lines=read(VIDEO/name/'script.json')
    if name=='ch37':
        src=TRIAL/'batch/ep37/b8'
        plan=read(TRIAL/'ch37/plan.json')
        if not (dest/'seg.json').exists():
            shutil.copytree(src/'seg',dest/'seg',dirs_exist_ok=True)
            for fn in ['seg.json','report.json']:
                shutil.copyfile(src/fn,dest/fn)
        trial=json.loads((src/'timeline.js').read_text('utf8').removeprefix('window.TL='))['lines']
        # Lines rewritten after the trial keep its grouping. lines/ch37.json lists only those.
        edits=read(HERE/'lines/ch37.json')
        changed={l['id']:l['text'] for l,t in zip(lines,trial) if l['text']!=t['text']}
        if [l['id'] for l in lines]!=[l['id'] for l in trial] or set(changed)!=set(edits):
            raise ValueError('ch37 changed')
        for key,text in changed.items():
            parts=[p for g in plan for p in g if p['id']==key]
            if [[p['who'],p['style']] for p in parts]!=[e[:2] for e in edits[key]]:
                raise ValueError(('ch37 speakers',key))
            positions=offsets(''.join(e[2] for e in edits[key]),text)
            for part,(_,_,say) in zip(parts,edits[key]):
                idx,positions=positions[:len(say)],positions[len(say):]
                part.update(say=say,offsets=idx,a=idx[0],b=idx[-1]+1,text=text[idx[0]:idx[-1]+1])
    else:
        dialogue=read(HERE/'lines'/f'{name}.json')
        if set(dialogue)!={l['id'] for l in lines if 'silent' not in l}:
            raise ValueError(f'{name}: line mismatch')
        plan=[]
        prior=None
        for line in lines:
            if 'silent' in line:
                prior=None
                continue
            key=line['id']
            # Keep the question, the one-word answer and its explanation together.
            # The model swallowed "不" at the end of a long narration take.
            if (name,key)==('ch08','p08.1'):
                prior=None
            parts=[]
            for who,style,s in dialogue[key]:
                if who!='n' and not (TRIAL/'wav'/f'cast-ref-{who}.wav').is_file():
                    raise ValueError((name,key,who))
                for piece in pieces(clean(s)):
                    if not re.search(r'[\u4e00-\u9fffA-Za-z]',piece) or re.search(r'\d',piece):
                        raise ValueError((name,key,piece))
                    parts.append(dict(id=key,who=who,style=style,say=piece))
            assert parts
            positions=offsets(''.join(p['say'] for p in parts),line['text'])
            for part in parts:
                length=len(part['say'])
                idx,positions=positions[:length],positions[length:]
                part['offsets']=idx
                part.update(a=idx[0],b=idx[-1]+1,text=line['text'][idx[0]:idx[-1]+1])
                if (prior and prior['id']!=key and prior['id'].split('.')[0]==key.split('.')[0]
                    and prior['post']<=.30 and plan[-1][-1]['who']==part['who']
                    and plan[-1][-1]['style']==part['style'] and plan[-1][-1]['id']!=key
                    and sum(len(p['say']) for p in plan[-1])+length<=108):
                    plan[-1].append(part)
                else:
                    plan.append([part])
                prior=line
    revised=readings(name,plan,lines)
    path=dest/'plan.json'
    if not path.exists() or read(path)!=plan:
        tmp=dest/'plan.tmp'
        tmp.write_text(json.dumps(plan,ensure_ascii=False,indent=1),'utf8')
        tmp.replace(path)
        (dest/'synth.done').unlink(missing_ok=True)
    if name=='ch37' and not revised and not (dest/'synth.done').exists() and read(dest/'seg.json')==read(src/'seg.json'):
        (dest/'synth.done').write_text('{"source":"ep37/b8"}','utf8')
    print(name,len(plan),'groups',sum(len(g) for g in plan),'segments')


if __name__=='__main__':
    for name in sys.argv[1:] or [f'ch{i:02d}' for i in range(1,42)]:
        assert re.fullmatch('ch[0-9]{2}',name)
        prepare(name)
