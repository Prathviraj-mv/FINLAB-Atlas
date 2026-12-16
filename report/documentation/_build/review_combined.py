from pathlib import Path
import json,re
from docx import Document
from pypdf import PdfReader
import pypdfium2 as pdfium
from PIL import Image,ImageDraw

BASE=Path(__file__).parent;ROOT=BASE.parents[1]
out=BASE/'combined_rendered';out.mkdir(exist_ok=True)
first=Document(ROOT/'combine'/'Complete Project Report.docx')
second=Document(ROOT/'documentation'/'Fin_Lab_Detailed_Project_Report.docx')
merged=Document(ROOT/'combine'/'combines.docx')
assert len(merged.inline_shapes)==len(first.inline_shapes)+len(second.inline_shapes)
normalize=lambda t:re.sub(r'\s+',' ',t).strip()
combined=normalize(' '.join(''.join(p.xpath('.//w:t/text()')) for p in merged.element.body.xpath('.//w:p')))
missing=[]
for label,doc in [('first',first),('second',second)]:
 for p in doc.paragraphs:
  if p.style.name.lower().startswith('toc'):continue
  value=normalize(''.join(p._p.xpath('.//w:t/text()')))
  if value and value not in combined:missing.append((label,value[:150]))
 for t in doc.tables:
  for r in t.rows:
   for c in r.cells:
    value=normalize(c.text)
    if value and value not in combined:missing.append((label,value[:150]))
assert not missing,missing
pdf=pdfium.PdfDocument(str(BASE/'combines.pdf'));reader=PdfReader(str(BASE/'combines.pdf'))
pages=[];summary=[];unchanged=[]
for i,page in enumerate(pdf):
 im=page.render(scale=96/72).to_pil().convert('RGB');pages.append(im)
 prior=out/f'page-{i+1:03d}.png'
 if prior.exists():
  with Image.open(prior) as old:
   if old.convert('RGB').tobytes()==im.tobytes():unchanged.append(i+1)
 im.save(prior)
 txt=reader.pages[i].extract_text() or ''
 summary.append({'page':i+1,'characters':len(txt),'start':txt[:160].replace('\n',' / '),'end':txt[-100:].replace('\n',' / ')})
for i in range(0,len(pages),4):
 sheet=Image.new('RGB',(1664,2180),'#ced2d5');draw=ImageDraw.Draw(sheet)
 for j,im in enumerate(pages[i:i+4]):
  x=(j%2)*832;y=(j//2)*1090;sheet.paste(im,(x+8,y+25));draw.text((x+10,y+5),f'PAGE {i+j+1}',fill='black')
 sheet.save(out/f'review-{i//4+1:02d}.png')
result={'pages':len(pdf),'image_placements':len(merged.inline_shapes),'missing_source_text':missing,'unchanged_previously_reviewed_pages':unchanged,'sparse_pages':[p for p in summary if p['characters']<70]}
(BASE/'combined_quality.json').write_text(json.dumps(result,indent=2))
(BASE/'combined_pages.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(result))
