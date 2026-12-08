"""v6 Item 6 ECO: add 16+16 BUFFER_COMPLEMENT pfet_03v3 20/0.28 (A: LOCAL_OUT-WELL, B: OUT-WELL) to the shipped
term_buffer (buffer_compensated_flat 4eeffd1a) in the free x<95 um, y 300-375 um region; same strap style as
termination_buffer_array_layout (M2+M3+M4 bars, via4 on the net's M5 trunk). Writes w/eco.gds (additions only)."""
import sys,os,json
os.environ['SVALBARD_PAD_IMAGE']='svalbard/librelane-gf180-guarded:2026.11'; os.environ['SVALBARD_MAGIC_TIMEOUT_S']='300'
sys.path.insert(0,'/home/ubuntu/svalbard-v6a-tb/projects/programmable_transceiver_platform/analog/pads')
from pathlib import Path
from layout import magic
work=Path(__file__).resolve().parent/'w'
A=json.load(open(work/'pcarr16.json')); pins,bbox,st=A['pins'],A['bbox'],A['strap']
TR={'WELL':(6.78,4.),'LOCAL_OUT':(11.78,20.),'OUT':(32.78,30.)}   # trunk left edge, width (M5)
GATE_X=122.52; GLANE=300.4; BLANE=301.6
cmds=['crashbackups stop','load eco','units microns']
def rect(l,x1,y1,x2,y2): cmds.extend([f'box values {min(x1,x2):.4f} {min(y1,y2):.4f} {max(x1,x2):.4f} {max(y1,y2):.4f}',f'paint {l}'])
def via(x,y,lo,hi):
    for m in range(lo,hi+1):
        h=.19 if m==1 else .22 if m==5 else .2; rect(f'metal{m}',x-h,y-h,x+h,y+h)
    for m in range(lo,hi):
        h=.13 if m==1 else .14; rect(f'via{m}',x-h,y-h,x+h,y+h)
def wire(l,x1,y1,x2,y2):
    h=.22 if l=='metal5' else .2; rect(l,min(x1,x2)-h,min(y1,y2)-h,max(x1,x2)+h,max(y1,y2)+h)
def strap(net,cx,cy,bars):
    tl,w=TR[net]
    for ya,yb in bars:
        ya+=cy; yb+=cy; xb=cx+st['x1']
        for l in ('metal2','metal3','metal4'): rect(l,tl,ya,xb,yb)
        rect('via2',tl+.3,ya+.3,xb-.3,yb-.3); rect('via3',tl+.3,ya+.3,xb-.3,yb-.3); rect('via4',tl+.3,ya+.3,tl+w-.3,yb-.3)
PL={'B':(72.,316.,'OUT'),'A':(85.,362.,'LOCAL_OUT')}
for k,(cx,cy,dnet) in PL.items():
    cmds+=[f'getcell pcarr16 child 0 0 parent {cx:.4f} {cy:.4f}',f'identify XN{k}']
    strap(dnet,cx,cy,st['d']); strap('WELL',cx,cy,st['s'])
    gx,gy=cx+pins[1][0],cy+pins[1][1]; bx,by=cx+pins[3][0],cy+pins[3][1]
    via(gx,gy,1,2); via(gx,gy,2,3); wire('metal3',gx,gy,gx,GLANE); via(gx,GLANE,3,4)
    via(bx,by,1,2); via(bx,by,2,3); wire('metal3',bx,by,bx,BLANE); via(bx,BLANE,3,4)
xs=[cx+pins[1][0] for cx,_,_ in PL.values()]; wire('metal4',min(xs),GLANE,GATE_X,GLANE); via(GATE_X,GLANE,4,5)
xb=[cx+pins[3][0] for cx,_,_ in PL.values()]; wire('metal4',TR['WELL'][0]+2,BLANE,max(xb),BLANE); via(TR['WELL'][0]+2,BLANE,4,5)
# LOCAL_OUT M5 trunk extension (shipped trunk 11.78-31.78 x 14.305-246.295) up past A's D bar
rect('metal5',11.78,246.0,31.78,PL['A'][1]+st['d'][0][1]+.5)
# ---- stage 2 (ECO2): 30+30 pfet_03v3 10/0.28 (A2: LOCAL_OUT-WELL under the LOCAL_OUT/WELL trunks, B2: OUT-WELL under
# the OUT trunk) in the free y 392-408 um band; gate lane y 393.4 to the GATE trunk (extended up), body lane y 392.4 to WELL
A2=json.load(open(work/'pcarr30w10.json')); p2,s2=A2['pins'],A2['strap']
GL2, BL2 = 393.4, 392.4
PL2={'B2':(47.5,401.,'OUT'),'A2':(18.9,401.,'LOCAL_OUT')}
st_save=st; st=s2
for k,(cx,cy,dnet) in PL2.items():
    cmds+=[f'getcell pcarr30w10 child 0 0 parent {cx:.4f} {cy:.4f}',f'identify XN{k}']
    strap(dnet,cx,cy,st['d']); strap('WELL',cx,cy,st['s'])
    gx,gy=cx+p2[1][0],cy+p2[1][1]; bx,by=cx+p2[3][0],cy+p2[3][1]
    via(gx,gy,1,2); via(gx,gy,2,3); wire('metal3',gx,gy,gx,GL2); via(gx,GL2,3,4)
    via(bx,by,1,2); via(bx,by,2,3); wire('metal3',bx,by,bx,BL2); via(bx,BL2,3,4)
st=st_save
# ECO2 gate lane joins the ECO1 gate lane through an M3 riser at x 4.0 (west of every strap): no new metal within 5 um of
# the VDD/VSS pins (macro_parity halo)
GX = 4.0; xs=[cx+p2[1][0] for cx,_,_ in PL2.values()]
wire('metal4',GX,GL2,max(xs),GL2); via(GX,GL2,3,4); wire('metal3',GX,GLANE,GX,GL2); via(GX,GLANE,3,4)
wire('metal4',GX,GLANE,min(cx+pins[1][0] for cx,_,_ in PL.values()),GLANE)
xb=[cx+p2[3][0] for cx,_,_ in PL2.values()]; wire('metal4',min(xb+[TR['WELL'][0]+2]),BL2,max(xb),BL2); via(TR['WELL'][0]+2,BL2,4,5)
rect('metal5',6.78,391.5,10.78,PL2['A2'][1]+s2['s'][0][1]+.6)          # WELL trunk (ends 391.74) up past the S bars
rect('metal5',11.78,360.0,31.78,PL2['A2'][1]+s2['d'][0][1]+.5)         # LOCAL_OUT trunk up past A2's D bar
if os.environ.get('ECO_STAGE')=='2': pass
cmds+=['select top cell','flatten eco_flat','load eco_flat','save','gds write eco.gds','quit -noprompt']
(work/'eco.tcl').write_text('\n'.join(cmds)+'\n'); r=magic(work,'eco.tcl'); print(r.returncode)
