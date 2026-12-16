from pathlib import Path
from PIL import Image,ImageDraw
from docx import Document
from pypdf import PdfReader
import pypdfium2 as pdfium
import json,re

BASE=Path(__file__).parent
OUT=BASE/'explanatory_rendered';OUT.mkdir(exist_ok=True)
PDF=BASE/'Fin_Lab_Detailed_Project_Report.pdf'
WORD=BASE.parent/'Fin_Lab_Detailed_Project_Report.docx'
doc=Document(WORD)
text='\n'.join(p.text for p in doc.paragraphs)+'\n'+'\n'.join(c.text for t in doc.tables for r in t.rows for c in r.cells)
assert not any(p.style.name=='Source Code' for p in doc.paragraphs)
for forbidden in ['"action"','sscanf','(int)(','def ','#include','const uint8_t','Readable source appendix','python -m','sys.exit','globalThis','atan2(']:
 assert forbidden not in text,forbidden
pdf=pdfium.PdfDocument(str(PDF));reader=PdfReader(str(PDF))
pages=[];summary=[];outliers=[]
for i,page in enumerate(pdf):
 im=page.render(scale=96/72).to_pil().convert('RGB');im.save(OUT/f'page-{i+1:03d}.png');pages.append(im)
 txt=reader.pages[i].extract_text() or ''
 summary.append({'page':i+1,'characters':len(txt),'start':txt[:160].replace('\n',' / ')})
 tp=page.get_textpage();tp.count_rects()
 for j in range(tp.count_rects()):
  l,bot,r,top=tp.get_rect(j)
  if l<65 or r>548 or bot<25 or top>760:outliers.append({'page':i+1,'rectangle':[l,bot,r,top]})
for i in range(0,len(pages),4):
 sheet=Image.new('RGB',(1664,2180),'#ced2d5');draw=ImageDraw.Draw(sheet)
 for j,im in enumerate(pages[i:i+4]):
  x=(j%2)*832;y=(j//2)*1090;sheet.paste(im,(x+8,y+25));draw.text((x+10,y+5),f'PAGE {i+j+1}',fill='black')
 sheet.save(OUT/f'review-{i//4+1:02d}.png')
result={'pages':len(pdf),'images':len(doc.inline_shapes),'code_listings':0,'code_examples':0,'outlying_text_rectangles':outliers,'sparse_pages':[p for p in summary if p['characters']<180]}
(BASE/'explanatory_quality.json').write_text(json.dumps(result,indent=2))
(BASE/'explanatory_pages.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(result))
