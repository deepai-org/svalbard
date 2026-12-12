import klayout.db as k,sys,collections,gzip,re,xml.etree.ElementTree as ET
tag=sys.argv[1]+'ctx'
l=k.Layout();l.read(tag+'.gds')
region=k.Region(l.top_cell().begin_shapes_rec(l.layer(999,0)))
counts=collections.Counter()
for m in ET.parse(gzip.open('/base/drc/chip_main/report.lyrdb.gz')).iter('item'):
 r=m.findtext('category').strip("'")
 for v in m.findall('values/value'):
  pts=[round(1000*float(x)) for x in re.findall(r'[-.\d]+',v.text.split(':')[1])]
  b=k.Box(min(pts[::2]),min(pts[1::2]),max(pts[::2]),max(pts[1::2])).enlarged(1)
  if not (k.Region(b)&region).is_empty():
   print(r,b)
   counts[r]+=1
   break
print(counts)
