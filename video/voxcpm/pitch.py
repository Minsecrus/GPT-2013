"""Locate outlying voice takes for a listening pass. F0 is not a speaker ID."""
import argparse
from pathlib import Path
import json
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from scipy.fft import rfft, irfft

ROOT = Path(__file__).resolve().parents[1]/'out'


def frequency(x):
    if len(x)<2880:
        return []
    y = resample_poly(x.astype(np.float32),1,6)
    frames = np.lib.stride_tricks.sliding_window_view(y,480)[::160].copy()
    frames -= frames.mean(axis=1,keepdims=True)
    power = np.sum(frames*frames,axis=1)
    frames = frames[power>max(.0001, power.max()*.012)]
    if not len(frames):
        return []
    # Normalized autocorrelation, prefer the shortest near-maximum lag.
    ac = irfft(abs(rfft(frames,n=1024))**2)[:,:121]
    energy = np.pad(np.cumsum(frames**2,axis=1), ((0,0),(1,0)))
    den = energy[:,480:359:-1]+energy[:,-1:]-energy[:,:121]
    score = 2*ac/(den+1e-9)
    peaks = (score[:,20:120]>score[:,19:119]) & (score[:,20:120]>=score[:,21:121])
    val = np.where(peaks,score[:,20:120],0)
    best=val.max(axis=1)
    pitches=8000/(20+np.argmax(val>=.9*best[:,None],axis=1))
    return pitches[best>.6].tolist()


def track(path):
    x,sr=sf.read(path)
    if sr!=48000:
        x=resample_poly(x,48000,sr)
    vals=frequency(x)
    return [round(v) for v in np.percentile(vals,[10,50,90])] if vals else [0,0,0]


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--first',action='store_true')
    args=p.parse_args()
    out=ROOT/'vox'
    base=out/'首版' if args.first else out
    refs={p.stem[9:]: track(p) for p in (ROOT/'tts-trial/wav').glob('cast-ref-*.wav')}
    data=[]
    for f in sorted(base.glob('ch??/plan.json')):
        for i,g in enumerate(json.loads(f.read_text('utf8'))):
            who=g[0]['who']
            if who=='n':
                continue
            wave=f.parent/'seg'/f'{i:03d}.wav'
            if wave.is_file():
                data.append([who,f.parent.name,i,g[0]['id'],*track(wave),''.join(p['say'] for p in g)])
    name='pitch-first' if args.first else 'pitch'
    (out/(name+'.json')).write_text(json.dumps(dict(refs=refs,takes=data),ensure_ascii=False,indent=1),'utf8')
    for who in sorted(refs):
        a=[r[5] for r in data if r[0]==who and r[5]]
        if a:
            print(who,refs[who],len(a),np.percentile(a,[5,25,50,75,95]).round().astype(int))


if __name__=='__main__':
    main()
