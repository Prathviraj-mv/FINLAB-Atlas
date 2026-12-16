from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from lxml import etree

base=Path(__file__).parent
source=base.parent/'Fin_Lab_Detailed_Project_Report.docx'
output=base/'fin_merge_source.docx'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
ns={'w':W};q=lambda s:'{'+W+'}'+s
with ZipFile(source) as zin:
 styles=etree.fromstring(zin.read('word/styles.xml'))
 mapping={s.get(q('styleId')):'FinLab_'+s.get(q('styleId')) for s in styles.findall('w:style',ns)}
 normal=mapping['Normal']
 with ZipFile(output,'w',ZIP_DEFLATED) as zout:
  for item in zin.infolist():
   data=zin.read(item.filename)
   if item.filename.startswith('word/') and item.filename.endswith('.xml'):
    root=etree.fromstring(data)
    for el in root.iter():
     if el.tag==q('style'):
      sid=el.get(q('styleId'))
      if sid in mapping:el.set(q('styleId'),mapping[sid])
      el.attrib.pop(q('default'),None)
      name=el.find(q('name'))
      if name is not None:name.set(q('val'),'Fin Lab '+name.get(q('val')))
     elif el.tag in [q(s) for s in ['pStyle','rStyle','tblStyle','basedOn','next','link','styleLink','numStyleLink']]:
      val=el.get(q('val'))
      if val in mapping:el.set(q('val'),mapping[val])
    for p in root.iter(q('p')):
     pr=p.find(q('pPr'))
     if pr is None:pr=etree.Element(q('pPr'));p.insert(0,pr)
     if pr.find(q('pStyle')) is None:
      style=etree.Element(q('pStyle'));style.set(q('val'),normal);pr.insert(0,style)
    data=etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
   zout.writestr(item,data)
print('Prepared independent report styles for merging.')
