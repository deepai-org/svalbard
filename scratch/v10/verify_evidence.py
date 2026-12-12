"""Reproduce archived observations, including negative results. Never promotes a chip."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
START=ROOT/'rf-startup'
SIGNAL=ROOT/'rf-signal'
WIRED=ROOT/'wired-enable'

def run(folder,script,*args,expected=None):
    result=subprocess.run([sys.executable,'-B',script,*args],cwd=folder,check=True,
                          stdout=subprocess.PIPE,env={**os.environ,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'})
    if expected and result.stdout!=(folder/expected).read_bytes():
        raise ValueError(f'{script} output differs from {expected}')
    print(folder.name,script,*args,'replayed',flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rtl',action='store_true',help='also rebuild all five Icarus SPI replays')
    p.add_argument('--release-root',type=Path,help='also verify both local v9 bundles and LVS inventory')
    args=p.parse_args()
    if not __debug__ or os.environ.get('PYTHONOPTIMIZE'):
        raise RuntimeError('Enable Python assertions for replay')
    for script in ['models.py','trace.py','rail_check.py','clock_check.py']:run(START,script)
    run(START,'rail_check.py','--board')
    for script in ['control_check.py','tap_check.py','capture.py','stages.py']:run(SIGNAL,script)
    run(SIGNAL,'front_compare.py','--test')
    for lo in ['cml','ideal','passive']:run(SIGNAL,'check_receive.py',f'evidence/{lo}-plus-op')
    run(SIGNAL,'front.py','evidence/front-cml-plus-pilot-0')
    run(WIRED,'toggle.py')
    run(WIRED,'replay.py')
    # Evaluate the trace directly. Treating an arbitrary exit 1 as the expected
    # negative result would also admit missing files or a broken parser.
    os.environ['OPENBLAS_NUM_THREADS']='1'
    sys.path.insert(0,str(START))
    import clock_check
    for corner in ['tt','ss']:
        data=clock_check.evaluate(START/'evidence'/('board-sparse-'+corner))
        if corner=='ss':
            assert data['pll_cdr.PH0']['rises_20_320']==14
            assert data['clockmux.HF']['rises_20_320']==1
            assert data['steps_above_4p1ps']==21
            assert {'sampling grid','pll_cdr.PH0','clockmux.HF division'}<=set(data['screen_failures'])
        if corner=='tt':
            assert data['pll_cdr.PH0']['rises_20_320']==26
            assert data['clockmux.HF']['rises_20_320']==2
            assert data['steps_above_4p1ps']==27
            assert {'sampling grid','pll_cdr.PH0','clockmux.HF division'}<=set(data['screen_failures'])
    sys.path.insert(0,str(SIGNAL))
    import front_compare
    ideal=front_compare.matched(SIGNAL/'evidence','ideal','plus','settled','0')
    assert ideal['peak_bin']==[3,3]
    assert abs(ideal['mixer']['q_minus_i_deg']-91.27)<.01
    assert all(x['periods']==1440 and not x['misses'] for x in ideal['switches'].values())
    buffered=front_compare.matched(SIGNAL/'evidence','cml','plus','settled','0')
    assert buffered['peak_bin']==[3,3]
    assert abs(buffered['mixer']['q_minus_i_deg']-87.70)<.01
    assert all(x['periods']==x['misses']==1440 for x in buffered['switches'].values())
    if args.rtl:
        for name,flags in [('spi-replay',[]),('spi-board',['--board']),
                           ('recovery',['--board','--recover']),
                           ('receiver-cml',['--board','--receiver']),
                           ('receiver-passive',['--board','--receiver','--passive'])]:
            run(START,'spi.py',*flags,expected=name+'.json')
    if args.release_root:
        root=str(args.release_root.resolve())
        run(ROOT/'lvs','audit.py',root,expected='v9.json')
        for script in ['review.py','negative.py']:run(ROOT/'fallback',script,root)
    print('Evidence reproduced. Electrical failures remain open. No GDS promotion.')

if __name__=='__main__':main()
