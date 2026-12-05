"""WTX-08 v4 sim wrapper: runs the s16 bench (scratch/wired_tx/s16/chain16.py, unchanged methods) with runs/results here.
usage: python3 wtx08.py '<chain16 json>'   |  python3 wtx08.py cal '<cal16 json>'"""
import sys, json
from pathlib import Path
H = Path(__file__).resolve().parent
S16 = Path('/home/ubuntu/svalbard/scratch/wired_tx/s16')
sys.path.insert(0, str(S16))
import chain16, chain14
from chain14 import C13
C13.XPAD_NODES['ATB_ESD_RAIL'] = 'VDD'   # old tx_rt model (KA row only): ESD rail tied to VDD
_d = C13.deck
def _deck(work, **kw):   # phase pass only: +60 ns window (the rc ring starts ~13 ns late at tt; 2 + 3 word periods was too short)
    if not kw.get('full'): kw['tstop'] = kw['tstop'] + 60e-9
    return _d(work, **kw)
C13.deck = _deck
C13.RUNS = H / 'runs'; chain14.RES = H / 'results'
NET = json.loads(open(H / 'net.json').read())['net'] if (H / 'net.json').exists() else None
if __name__ == '__main__':
    if sys.argv[1] == 'cal':
        import cal16, blkcal
        blkcal.HERE = H / 'cal'; (H / 'cal' / 'res').mkdir(parents=True, exist_ok=True)
        kw = json.loads(sys.argv[2])
        if NET: kw.setdefault('top_ext', NET)
        kw = chain16.setup(kw); o = blkcal.run(**kw)
        (H / 'cal' / 'res' / f'{o["tag"]}.json').write_text(json.dumps(o, indent=1)); print(json.dumps(o)[:3000])
    else:
        kw = json.loads(sys.argv[1])
        rf = kw.pop('ringfile', None)
        if rf: C13.RINGFILE['layout'] = Path(rf); C13.RINGLABEL['layout'] = kw.pop('ringlabel', Path(rf).name)
        if NET: kw.setdefault('top_ext', NET)
        print(C13.summ(chain16.run(**kw)), flush=True)
