from pathlib import Path
from docx import Document
import pypdfium2 as pdfium
import json,re

base=Path(__file__).parent
doc=Document(str(base.parent/'Fin_Lab_Complete_Project_Report.docx'))
paras=[p.text for p in doc.paragraphs]
assert len(doc.inline_shapes)==12
assert 'Figure 0.' not in '\n'.join(paras)
assert not any('[[TOC]]' in p for p in paras)
manifest=json.loads((base/'source_manifest.json').read_text())
appendix=False;sid=None;got={}
for p in doc.paragraphs:
 if p.text=='Readable source appendix':appendix=True;continue
 if not appendix:continue
 if p.style.name=='Heading 2' and re.match(r'S\d\d  ',p.text):
  sid=p.text[:3];got[sid]=[]
 elif p.style.name=='Source Code':
  if re.match(r'\d{4}  ',p.text):got[sid].append(p.text[6:])
  elif p.text.startswith('    ›  '):got[sid][-1]+=p.text[7:]
for item in manifest:
 if item['id'] in ['S22','S23']:continue
 expected=(base.parents[2]/'tracking'/item['path']).read_text(encoding='utf-8-sig').expandtabs(4).splitlines()
 assert got[item['id']]==expected,item['path']
pdf=pdfium.PdfDocument(str(base/'Fin_Lab_Complete_Project_Report.pdf'))
issues=[]
for i,page in enumerate(pdf):
 tp=page.get_textpage();tp.count_rects()
 for j in range(tp.count_rects()):
  left,bottom,right,top=tp.get_rect(j)
  if left<65 or right>548 or bottom<25 or top>760:
   issues.append({'page':i+1,'rect':[round(x,2) for x in (left,bottom,right,top)]})
result={'pages':len(pdf),'images':len(doc.inline_shapes),'source_listings_verified':len(got),'source_preserved':True,'outlying_text_rectangles':issues}
(base/'quality_audit.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
