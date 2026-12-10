"""Construct the projected metal-fill keepout around the shielded LO wiring."""
import json
import klayout.db as db

def lo_fill_region(tracks, fanout):
    result=db.Region()
    def stroke(path,widths,tapers=()):
        for i,((z,x,y),(zz,u,v)) in enumerate(zip(path,path[1:])):
            x,y,u,v=[round(t*1000) for t in (x,y,u,v)]
            half=450 if z!=zz else round(widths[z-3]*500)
            if i in tapers:half=220 if z==5 else 140
            result.insert(db.Box(min(x,u)-half,min(y,v)-half,max(x,u)+half,max(y,v)+half))
    for name,branch in tracks['branches'].items():
        for net,t in branch['tracks'].items():
            width=tracks.get('width_um',1.32)
            stroke(t['path'],[tracks.get('shield_width_um',width) if net.startswith('VSS') else width]*3)
            if net.startswith('VSS'):continue
            files=list(fanout.glob(name+'-'+net+'-*.json'))
            if len(files)!=2:raise ValueError((name,net,'missing fanout'))
            for file in files:
                route=json.loads(file.read_text())
                stroke([[int(z[-1]),x,y] for z,x,y in route['path']],route['width_um'],route.get('taper_steps',[]))
    return result.merged().sized(1200).merged()
