"""Distributed RF signal routes, mutual C inside the deck, grounded outside."""
import gzip, hashlib, re
from pathlib import Path
from collections import Counter

spef=Path(__file__).resolve().parents[2]/'v9/rf-tx/tx-spacing-eco/top_max.spef.gz'
nets="""CDRPH[0] CDRPH[1] PRE_HF_CK CDR_REF CDR_HOLD CDR_VCTRL
c_pll_cdr_en c_cdr_en BIAS_pll_ring_rx PLL_CDR_FBCK PLL_CDR_LOCK h2d_clk
PREF BIAS_cdr ATBN_cdr_bias c_cdr_pfd_mode CONV_CLK ATBN_pll_ibias""".split()

def extract():
    data=gzip.decompress(spef.read_bytes())
    sha=hashlib.sha256(data).hexdigest()
    assert sha.startswith('c9e921ee')
    s=data.decode()
    assert '*C_UNIT 1 PF' in s and '*R_UNIT 1 OHM' in s
    names=dict(re.findall(r'^(\*\d+) (\S+)$',s,re.M))
    blocks={names[b.split()[0]]:b.split('*END')[0] for b in s.split('*D_NET ')[1:]}
    nodes={}
    pins={}
    edges=[]
    caps=[]
    report={}
    for net in nets:
        block=blocks[net]
        con,rc=block.split('*CAP')
        c,r=rc.split('*RES')
        total=float(con.split()[1])
        subtotal=0
        connected=set()
        for line in r.strip().splitlines():
            _,a,b,val=line.split()
            connected.update([a,b])
            edges.append((a,b,val))
        for token in sorted(connected):
            assert token not in nodes
            nodes[token]='w'+str(len(nodes))
        for token in re.findall(r'^\*I (\S+) ',con,re.M):
            inst,pin=token.split(':')
            pins[names[inst]+'.'+pin]=nodes[token]
        for line in c.strip().splitlines():
            _,a,*other,val=line.split()
            if a not in connected and other: a,other=other[0],[a]
            assert a in connected
            subtotal+=float(val)
            if float(val)>0:
                caps.append((a,other[0] if other else None,val))
        assert abs(subtotal-total)<1e-4,(net,subtotal,total)
        report[net]=dict(cap_pF=total,nodes=len(connected))
    deck=[f'Rroute{i} {nodes[a]} {nodes[b]} {v}' for i,(a,b,v) in enumerate(edges)]
    pairs=Counter((a,b,v) for a,b,v in caps if b in nodes)
    for i,(a,b,v) in enumerate(caps):
        if b in nodes:
            assert pairs[a,b,v]==pairs[b,a,v]
            if a>b:continue
        deck.append(f'Croute{i} {nodes[a]} {nodes.get(b,"0")} {v}p')
    return '\n'.join(deck)+'\n',pins,dict(spef_sha=sha,nets=report,mutual=sum(pairs.values())//2)

if __name__=='__main__':
    deck,pins,info=extract()
    print(len(deck.splitlines()),info['mutual'])
    print(' '.join(k for k in pins if 'diode' not in k))
