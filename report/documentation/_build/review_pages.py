from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import pypdfium2 as pdfium
from pypdf import PdfReader
import json

base=Path(__file__).parent
pdf=base/'Fin_Lab_Complete_Project_Report.pdf'
out=base/'rendered';out.mkdir(exist_ok=True)
doc=pdfium.PdfDocument(str(pdf));reader=PdfReader(str(pdf))
summary=[];pages=[]
for i in range(len(doc)):
 page=doc[i];im=page.render(scale=96/72).to_pil().convert('RGB');im.save(out/f'page-{i+1:03d}.png');pages.append(im)
 txt=reader.pages[i].extract_text() or ''
 summary.append({'page':i+1,'chars':len(txt),'start':txt[:190].replace('\n',' / '),'end':txt[-100:].replace('\n',' / ')})
for i in range(0,len(pages),4):
 sheet=Image.new('RGB',(1664,2180),'#ced2d5');draw=ImageDraw.Draw(sheet)
 for j,im in enumerate(pages[i:i+4]):
  x=(j%2)*832;y=(j//2)*1090
  sheet.paste(im,(x+8,y+25));draw.text((x+10,y+5),f'PAGE {i+j+1}',fill='black')
 sheet.save(out/f'review-{i//4+1:02d}.png')
(base/'page_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps({'pages':len(doc),'review_sheets':(len(doc)+3)//4,'very_short_pages':[x for x in summary if x['chars']<180]}))
