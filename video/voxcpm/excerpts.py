"""Extract time-indexed review snippets from a staged voice track, without the effects mix."""
import argparse
import base64
import io
import wave

from review import REV, OUT, ORIG, read, lines, corresponding


def excerpt(scene, position, seconds, output):
    # 3:1 decimation of a 48 kHz mono voice, with a short anti-alias filter.
    import audioop
    with wave.open(str(scene/'voice.wav')) as src:
        if (src.getframerate(), src.getnchannels(), src.getsampwidth()) != (48000,1,2):
            raise ValueError(scene)
        start = max(0,position-seconds*.43)
        src.setpos(round(start*48000))
        pcm = src.readframes(round(seconds*48000))
        samples = audioop.ratecv(pcm,2,1,48000,16000,None,1,2)[0]
        output.extend(samples)
        output.extend(bytes(8000))


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument('batch',help='JSON list of scene, line ID and time in the first version')
    cli.add_argument('offset',type=int)
    cli.add_argument('count',type=int)
    cli.add_argument('--seconds',type=float,default=4)
    cli.add_argument('--first',action='store_true')
    args=cli.parse_args()
    base = ORIG if (ORIG/'验收.json').is_file() else OUT
    path = REV/args.batch
    rows=read(path)
    cache={}
    audio=bytearray()
    for i in range(args.offset,min(len(rows),args.offset+args.count)):
        r=rows[i]
        scene=r['scene']
        idx=r['id']
        t=r['time']
        folder=(base if args.first else OUT)/scene
        for root in [base/scene,folder]:
            if root not in cache:
                cache[root]=lines(read(root/'timeline.js'))
        old,new = cache[base/scene][idx],cache[folder][idx]
        current = t if args.first else corresponding(old,new,t)
        print(i, round(len(audio)/32000,2), scene, idx, round(current,2), r.get('word',''),r.get('want',''))
        excerpt(folder,current,args.seconds,audio)
    if not audio or len(audio)>730000:
        raise ValueError(f'Needs 1-22 seconds of audio, got {len(audio)/32000}')
    buf=io.BytesIO()
    with wave.open(buf,'wb') as dest:
        dest.setparams((1,2,16000,0,'NONE','not compressed'))
        dest.writeframes(audio)
    print('===WAVE===')
    print(base64.b64encode(buf.getvalue()).decode('ascii'))


if __name__=='__main__':
    main()
