import json,math,subprocess,os
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
ROOT=Path(__file__).resolve().parent;out=ROOT;s=json.loads((out/'summaries.json').read_text())['C'];groups={(x['sample_id'],x['mode']):x for x in s['groups']}
path=out/'expanded-latency.pdf';c=canvas.Canvas(str(path),pagesize=(680,320));colors=['#2563eb','#0f8d75','#d99010','#8b5cf6'];modes=['S0','S1','S2','S3'];ids=list(s['input_sha256'])
def text(x,y,t,size=11):c.setFont('Helvetica',size);c.setFillColor(HexColor('#182333'));c.drawString(x,y,t)
left,bottom,w,h=52,38,602,224;top=7
text(16,296,'iPhone 15 Pro Max | Additional eight images',15)
for i,m in enumerate(modes):
 c.setFillColor(HexColor(colors[i]));c.rect(380+i*67,278,11,9,fill=1,stroke=0);text(396+i*67,278,m,11)
text(13,267,'Seconds',10)
for n in range(top+1):
 y=bottom+h*n/top;c.setStrokeColor(HexColor('#D9DDE3'));c.setLineWidth(.5);c.line(left,y,left+w,y);text(28,y-3,str(n),10)
for j,sid in enumerate(ids):
 center=left+w*(j+.5)/len(ids)
 for i,m in enumerate(modes):
  g=groups[sid,m];x=center+(i-1.5)*13;v=g['mean_ms']/1000;sd=g['sd_ms']/1000
  c.setFillColor(HexColor(colors[i]));c.rect(x-5,bottom,10,v/top*h,fill=1,stroke=0)
  c.setStrokeColor(HexColor('#202B3A'));c.setLineWidth(.7);lo=bottom+(v-sd)/top*h;hi=bottom+(v+sd)/top*h;c.line(x,lo,x,hi);c.line(x-3,lo,x+3,lo);c.line(x-3,hi,x+3,hi)
 text(center-7,bottom-17,sid,11)
text(52,5,'Mean +/- sample SD; n=10 per image/partition. Inputs 10 and 14 have OCR differences across partitions.',10)
c.save()
print(path)
