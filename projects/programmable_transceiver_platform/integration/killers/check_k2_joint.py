"""Exercise shared-edge, gap, point and current controls with KLayout integer shapes."""
import klayout.db as db
from k2_joint import shared_dbu, status
def region(*coords):
    return db.Region(db.Box(*coords))
grid={'M4':region(0,0,1000,1000),'M5':db.Region()}
for x,y,length in [(0,100,280),(-1,100,0),(0,1000,0),(0,999,1)]:
    wire=region(x-700,y,x,y+280)
    assert shared_dbu({'M4':wire},grid)==length
    assert shared_dbu({'M5':wire},grid)==0
assert status(0,0,0,0,0,0)=='NO JOINT'
assert status(0,0,280,0,0,0)=='edge'
assert status(0,0,280,0.001,0,0)=='OVER'
assert status(1,0,0,3,5.6,13.5)=='OVER'
assert status(1,0,0,7,5.6,0)=='OVER'
assert status(0,1,0,10,20.9,0)=='plate'
print('Edge, gap, corner, wrong layer, partial contact, capacity and drop controls passed')
