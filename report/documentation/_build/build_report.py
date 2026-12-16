from pathlib import Path
import ast,hashlib,json,subprocess,textwrap,re
from datetime import datetime
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from content import CONTENT

WORKSPACE=Path(__file__).resolve().parents[3]
REPORT_ROOT=WORKSPACE/'report'
ROOT=WORKSPACE/'tracking'
BUILD=Path(__file__).parent
OUTPUT=REPORT_ROOT/'documentation'/'Fin_Lab_Complete_Project_Report.docx'
NODE=r'C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt\dependencies\node\bin\node.exe'
FILES=[
 ('S01','README.md','Project instructions and stated workflows'),
 ('S02','app/index.html','Interface structure and script order'),
 ('S03','app/app.js','Application state, bench controls, camera lifecycle and telemetry'),
 ('S04','app/scene.js','WebGL renderer, display mesh selection and illustrative pivots'),
 ('S05','app/balloon-view.js','Browser color detector, angle conversion and vision sender'),
 ('S06','app/telemetry.js','MPU parser, frame transform and pose helpers'),
 ('S07','bridge/read_mpu_com7.py','HTTP bridge, serial ownership, endpoints and protocol'),
 ('S08','bridge/balloon_preview.py','Optional JPEG analysis and per-session desktop tracker'),
 ('S09','firmware/active_fin_control/active_fin_control.ino','Current firmware and control behavior'),
 ('S10','X Balloon_tracking/config.py','Desktop configuration defaults'),
 ('S11','X Balloon_tracking/balloon_detector.py','Desktop image segmentation and contour selection'),
 ('S12','X Balloon_tracking/balloon_tracker.py','Smoothing, optical flow, prediction and loss states'),
 ('S13','X Balloon_tracking/camera.py','Threaded desktop camera acquisition'),
 ('S14','app/styles.css','Browser layout, responsive presentation and visual states'),
 ('S15','X Balloon_tracking/offset_calculator.py','Desktop pinhole angle calculations'),
 ('S16','X Balloon_tracking/main_window.py','Desktop controls and annotated visualization'),
 ('S17','X Balloon_tracking/main.py','Desktop application entry point'),
 ('S18','X Balloon_tracking/requirements.txt','Recorded desktop package requirements'),
 ('S19','X Balloon_tracking/ardunio code/balloon_fins/balloon_fins.ino','Alternative four-angle firmware'),
 ('S20','X Balloon_tracking/ardunio code/servo_90_test/servo_90_test.ino','Fixed 90-degree servo test'),
 ('S21','run_fin_lab.py','COM7 convenience launcher'),
 ('S22','cad/ACtIVE FIN.step','Original CAD exchange assembly'),
 ('S23','app/cad-model.js','Generated exterior display mesh'),
]

def checks():
 result={'date':'2026-12-05','python_syntax':[],'javascript_syntax':[],'hardware_accessed':False}
 for sid,rel,_ in FILES:
  p=ROOT/rel
  if p.suffix=='.py':
   ast.parse(p.read_text(encoding='utf-8-sig'),filename=rel);result['python_syntax'].append(rel)
  elif p.suffix=='.js':
   proc=subprocess.run([NODE,'--check',str(p)],capture_output=True,text=True)
   if proc.returncode:raise RuntimeError(proc.stderr)
   result['javascript_syntax'].append(rel)
 result['python_count']=len(result['python_syntax']);result['javascript_count']=len(result['javascript_syntax'])
 (BUILD/'verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
 return result

def field(p,code):
 f=OxmlElement('w:fldSimple');f.set(qn('w:instr'),code);p._p.append(f)

def shade(cell,color):
 pr=cell._tc.get_or_add_tcPr();s=OxmlElement('w:shd');s.set(qn('w:fill'),color);pr.append(s)

def table(doc,rows,widths=None):
 t=doc.add_table(rows=1,cols=len(rows[0]));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
 if widths is None:
  widths={2:[2.0,4.5],3:[1.45,2.45,2.6],4:[1.2,1.75,1.75,1.8],5:[.65,.7,2.3,1.35,1.5]}.get(len(rows[0]),[6.5/len(rows[0])]*len(rows[0]))
 for c,w in zip(t.columns,widths):c.width=Inches(w)
 for ri,row in enumerate(rows):
  cells=t.rows[0].cells if ri==0 else t.add_row().cells
  trPr=cells[0]._tc.getparent().get_or_add_trPr()
  if ri==0:
   rep=OxmlElement('w:tblHeader');rep.set(qn('w:val'),'true');trPr.append(rep)
  cant=OxmlElement('w:cantSplit');trPr.append(cant)
  for ci,(c,txt) in enumerate(zip(cells,row)):
   c.width=Inches(widths[ci]);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.TOP
   c.text=txt
   for p in c.paragraphs:
    p.style=doc.styles['Table Text'];p.paragraph_format.keep_with_next=(ri==0)
    for r in p.runs:r.bold=ri==0
   if ri==0:shade(c,'E4E9ED')
   elif ri%2==0:shade(c,'F6F7F8')
 pr=t._tbl.tblPr
 borders=OxmlElement('w:tblBorders')
 for edge in ['top','left','bottom','right','insideH','insideV']:
  item=OxmlElement('w:'+edge)
  for key,value in [('val','single'),('sz','4'),('color','D9D9D9')]:item.set(qn('w:'+key),value)
  borders.append(item)
 pr.append(borders)
 margins=OxmlElement('w:tblCellMar')
 for edge in ['top','left','bottom','right']:
  item=OxmlElement('w:'+edge);item.set(qn('w:w'),'85');item.set(qn('w:type'),'dxa');margins.append(item)
 pr.append(margins)
 doc.add_paragraph().paragraph_format.space_after=Pt(2)
 return t

def pic(doc,name,caption,figure):
 p=doc.add_paragraph();p.paragraph_format.keep_with_next=True;p.paragraph_format.space_before=Pt(8)
 p.add_run().add_picture(str(BUILD/'images'/name),width=Inches(6.45))
 # Native alternative text in the picture's drawing properties.
 for dp in p._p.xpath('.//wp:docPr'):dp.set('descr',caption)
 label=f'Figure {figure}. ' if figure else ''
 p=doc.add_paragraph(label+caption,'Caption');p.paragraph_format.keep_with_next=False

def setup(doc):
 sec=doc.sections[0];sec.page_width=Inches(8.5);sec.page_height=Inches(11)
 sec.top_margin=sec.bottom_margin=sec.left_margin=sec.right_margin=Inches(1)
 sec.header_distance=sec.footer_distance=Inches(.45)
 for name in ['Normal','Title','Subtitle','Heading 1','Heading 2','Heading 3','Caption','Header','Footer','List Number','List Bullet','TOC 1','TOC 2']:
  if name not in doc.styles:continue
  s=doc.styles[name];s.font.name='Times New Roman';s.font.color.rgb=RGBColor(0,0,0)
  rpr=s.element.get_or_add_rPr();rf=rpr.find(qn('w:rFonts'))
  if rf is not None:
   for key in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:
    if qn('w:'+key) in rf.attrib:del rf.attrib[qn('w:'+key)]
 norm=doc.styles['Normal'];norm.font.size=Pt(12)
 norm.paragraph_format.line_spacing=1.1;norm.paragraph_format.space_after=Pt(6)
 for name,size in [('Title',19),('Heading 1',15),('Heading 2',13),('Heading 3',12)]:
  s=doc.styles[name];s.font.size=Pt(size);s.font.bold=True
  s.paragraph_format.space_before=Pt(12);s.paragraph_format.space_after=Pt(6);s.paragraph_format.keep_with_next=True
 for b in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):b.set(qn('w:val'),'nil')
 for name,size in [('Caption',10),('Header',9),('Footer',9)]:doc.styles[name].font.size=Pt(size)
 for name,size in [('Table Text',10.5),('Source Code',9.5),('Source Note',10)]:
  s=doc.styles.add_style(name,1);s.base_style=norm;s.font.name='Times New Roman';s.font.size=Pt(size)
  s.paragraph_format.space_before=Pt(0);s.paragraph_format.space_after=Pt(0 if name=='Source Code' else 3)
  s.paragraph_format.line_spacing=Pt(10.3) if name=='Source Code' else 1.05
  s.paragraph_format.widow_control=True
 for name in ['TOC 1','TOC 2']:
  if name in doc.styles:
   doc.styles[name].font.size=Pt(11)
   doc.styles[name].paragraph_format.space_after=Pt(3)
 header=sec.header.paragraphs[0];header.text='FIN LAB   Project record';header.style='Header'
 p=sec.footer.paragraphs[0];p.style='Footer';p.add_run('5 December 2026')
 tab=OxmlElement('w:ptab')
 for k,v in [('alignment','right'),('relativeTo','margin'),('leader','none')]:tab.set(qn('w:'+k),v)
 p.add_run()._r.append(tab);p.add_run('Page ');field(p,'PAGE')
 props=doc.core_properties;props.title='Fin Lab: Complete Project Report';props.subject='Current implementation, operating reference and readable source appendix'
 props.author='';props.last_modified_by='';props.keywords='Fin Lab, active fins, Arduino, MPU6050, balloon tracking'
 props.comments='Prepared from the local source snapshot dated 5 December 2026.'

def add_content(doc):
 lines=CONTENT.strip().splitlines();i=0;chapter=0;figure=0;list_id=None
 while i<len(lines):
  line=lines[i].strip()
  if not line:i+=1;continue
  if line.startswith('# '):
   chapter+=1
   p=doc.add_paragraph(f'{chapter}. {line[2:]}','Heading 1');p.paragraph_format.page_break_before=True
  elif line.startswith('## '):doc.add_paragraph(line[3:],'Heading 2')
  elif line.startswith('@figure '):
   file,cap=line[8:].split('|',1);figure+=1;pic(doc,file,cap,figure)
  elif line.startswith('|'):
   rows=[]
   while i<len(lines) and lines[i].strip().startswith('|'):
    rows.append([x.strip() for x in lines[i].strip().strip('|').split('|')]);i+=1
   table(doc,rows);continue
  elif re.match(r'^\d+\. ',line):
   if line.startswith('1. '):
    nums=doc.part.numbering_part.element
    old=doc.styles['List Number'].element.xpath('./w:pPr/w:numPr/w:numId')[0].get(qn('w:val'))
    abstract=nums.xpath(f'./w:num[@w:numId="{old}"]/w:abstractNumId')[0].get(qn('w:val'))
    list_id=max(int(n.get(qn('w:numId'))) for n in nums.xpath('./w:num'))+1
    num=OxmlElement('w:num');num.set(qn('w:numId'),str(list_id))
    a=OxmlElement('w:abstractNumId');a.set(qn('w:val'),abstract);num.append(a)
    override=OxmlElement('w:lvlOverride');override.set(qn('w:ilvl'),'0')
    start=OxmlElement('w:startOverride');start.set(qn('w:val'),'1');override.append(start);num.append(override);nums.append(num)
   p=doc.add_paragraph(re.sub(r'^\d+\. ','',line),'List Number')
   pr=p._p.get_or_add_pPr();np=OxmlElement('w:numPr');nid=OxmlElement('w:numId');nid.set(qn('w:val'),str(list_id));np.append(nid);pr.append(np)
  else:doc.add_paragraph(line)
  i+=1
 return chapter,figure

def register(doc,verification):
 p=doc.add_paragraph('Source register and review evidence','Heading 1');p.paragraph_format.page_break_before=True
 doc.add_paragraph('Each source identifier names a local file in the reviewed project folder. References in the main text point to these primary implementation records. The appendix reproduces the readable sources, including line numbers. SHA-256 prefixes identify the reviewed bytes; the full hashes are retained in the build manifest.')
 manifest=[]
 for sid,rel,purpose in FILES:
  p=ROOT/rel;data=p.read_bytes();digest=hashlib.sha256(data).hexdigest();lines=len(data.decode('utf-8-sig',errors='replace').splitlines())
  manifest.append({'id':sid,'path':rel,'bytes':len(data),'lines':lines,'sha256':digest})
  h=doc.add_paragraph(f'{sid}  {rel}','Heading 2')
  doc.add_paragraph(purpose+'.','Source Note')
  doc.add_paragraph(f'{len(data):,} bytes; {lines:,} lines; SHA-256 prefix {digest[:20]}.','Source Note')
 doc.add_paragraph('V01  Browser capture','Heading 2')
 doc.add_paragraph('Six screenshots captured from the supplied interface in headless Chrome. A generated video frame was supplied for the synthetic detector illustration. No physical camera permission, COM connection or servo command was used. Capture recorded zero uncaught page errors.','Source Note')
 doc.add_paragraph('V02  Syntax checks','Heading 2')
 doc.add_paragraph(f'{verification["python_count"]} Python files parsed successfully with ast.parse; {verification["javascript_count"]} JavaScript files passed node --check. The checks include the generated CAD JavaScript, and exclude bytecode, IDE files and the report-generation scripts. Arduino compilation and hardware tests were not run.','Source Note')
 (BUILD/'source_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')

def appendix(doc):
 p=doc.add_paragraph('Readable source appendix','Heading 1');p.paragraph_format.page_break_before=True
 doc.add_paragraph('The following listings preserve the readable project files as reviewed. Line-number prefixes are editorial aids and are not part of the code. Wrapped continuations begin with a right-pointing marker. Whitespace indentation is preserved as text, although this printed reference is not intended to be copied in place of the original files.')
 doc.add_paragraph('The packed base64 mesh in S23 and the 77.5 MB STEP body in S22 remain in their original files. Printing that machine data would obscure the implementation without adding a useful explanation. Their sizes, hashes, format and role are recorded in the source register and main report. Python cache files and IDE settings are likewise not reproduced.')
 for sid,rel,purpose in FILES:
  if sid in ['S22','S23']:continue
  p=doc.add_paragraph(f'{sid}  {rel}','Heading 2');p.paragraph_format.page_break_before=False
  note=doc.add_paragraph(purpose+'.','Source Note');note.paragraph_format.keep_with_next=True
  for n,line in enumerate((ROOT/rel).read_text(encoding='utf-8-sig').splitlines(),1):
   line=line.expandtabs(4)
   chunks=textwrap.wrap(line,width=105,replace_whitespace=False,drop_whitespace=False,break_long_words=True,break_on_hyphens=False) or ['']
   for j,chunk in enumerate(chunks):
    prefix=f'{n:04d}  ' if j==0 else '    ›  '
    p=doc.add_paragraph(prefix+chunk,'Source Code')
    p.paragraph_format.keep_with_next=False
 doc.add_paragraph('End of reviewed source snapshot','Heading 2')
 doc.add_paragraph('The report describes the files reviewed on 5 December 2026. Later code or hardware changes should be recorded in a new revision.','Source Note')

def build():
 v=checks();doc=Document();setup(doc)
 p=doc.add_paragraph('Fin Lab','Title');p.paragraph_format.space_before=Pt(12)
 doc.add_paragraph('Complete project report','Subtitle')
 doc.add_paragraph('Four-fin assembly, Arduino control, live orientation and balloon tracking')
 pic(doc,'01_dashboard.png','Current assembly display and offline dashboard. No live hardware data is shown.',0)
 doc.add_paragraph('Source snapshot: 5 December 2026')
 doc.add_paragraph('A detailed record of the work present in the project, with operating procedures, diagrams, protocol references, known gaps and a readable source appendix.')
 doc.add_paragraph('Read the project status first, then use the contents to reach the subsystem you need. Figures labelled synthetic or illustrative explain software behavior and should not be treated as physical test evidence. Source identifiers connect the explanation to the file register and complete readable listings.')
 doc.add_page_break();doc.add_paragraph('Contents','Title')
 p=doc.add_paragraph();field(p,'TOC \\o "1-1" \\h \\z \\u')
 chapters,figures=add_content(doc);register(doc,v);appendix(doc)
 doc.save(OUTPUT)
 print(json.dumps({'output':str(OUTPUT),'chapters':chapters,'figures':figures+1,'words_main':len(CONTENT.split()),'python_checked':v['python_count'],'javascript_checked':v['javascript_count']}))

if __name__=='__main__':build()
