from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import math

OUT=Path(__file__).parent/'images'
FONT='C:/Windows/Fonts/arial.ttf'
BOLD='C:/Windows/Fonts/arialbd.ttf'
INK='#202a33'; BLUE='#345d7e'; LIGHT='#eaf0f4'; GRAY='#667581'
def font(s=30,b=False): return ImageFont.truetype(BOLD if b else FONT,s)
def canvas(title,sub='',size=(1800,1050)):
 im=Image.new('RGB',size,'white');d=ImageDraw.Draw(im)
 d.text((65,40),title,font=font(45,True),fill=INK)
 d.text((65,105),sub,font=font(26),fill=GRAY)
 return im,d
def box(d,rect,title,body='',color=LIGHT):
 d.rounded_rectangle(rect,radius=15,fill=color,outline='#b8c7d2',width=3)
 x,y,x2,y2=rect;d.text((x+24,y+22),title,font=font(31,True),fill=INK)
 for i,line in enumerate(body.split('\n')):d.text((x+24,y+74+i*37),line,font=font(27),fill=INK)
def arrow(d,a,b,label=''):
 d.line((a,b),fill=BLUE,width=5)
 theta=math.atan2(b[1]-a[1],b[0]-a[0]);sz=18
 p=[b,(b[0]-sz*math.cos(theta-.5),b[1]-sz*math.sin(theta-.5)),(b[0]-sz*math.cos(theta+.5),b[1]-sz*math.sin(theta+.5))]
 d.polygon(p,fill=BLUE)
 if label:
  tw=d.textbbox((0,0),label,font=font(23))[2]
  tx=(a[0]+b[0])/2-tw/2 if abs(b[0]-a[0])>abs(b[1]-a[1]) else (a[0]+b[0])/2+10
  d.text((tx,(a[1]+b[1])/2+9),label,font=font(23),fill=BLUE)
def save(im,name):im.save(OUT/name)

def make():
 im,d=canvas('Fin Lab: the two paths through the system','Architecture drawn from the source files; hardware performance is not implied.')
 box(d,(65,205,515,440),'Browser dashboard','3D model and bench controls\nCamera color detection\nLocal browser calibration')
 box(d,(675,205,1125,440),'Python bridge','HTTP on 127.0.0.1:8765\n/imu event stream\n/servo command validation')
 box(d,(1285,205,1735,440),'Arduino firmware','MPU6050 estimation\nLIVE / BENCH selection\nFour servo commands')
 arrow(d,(515,280),(675,280),'HTTP');arrow(d,(1125,280),(1285,280),'USB serial')
 arrow(d,(1285,390),(1125,390));arrow(d,(675,390),(515,390))
 box(d,(1285,610,1735,835),'Physical assembly','MPU6050 on I²C\nServos on D3, D9, D5, D6\nExternal servo power')
 arrow(d,(1510,440),(1510,610),'measure / actuate')
 box(d,(65,610,1125,835),'Separate desktop tracker','OpenCV detector + tracker + PySide6 viewer\nOptional JPEG analysis endpoint exists in bridge/balloon_preview.py\nCurrent browser tracker does not call that endpoint')
 save(im,'07_architecture.png')

 im,d=canvas('Connection map for the current firmware','Logical connections only. Supply ratings and sensor breakout voltage must be checked on the actual parts.')
 box(d,(650,220,1110,675),'Arduino Uno','USB serial: 115200 baud\nSDA: A4    SCL: A5\nMPU address: 0x68\nServo signal outputs:\nCH1 D3    CH2 D9\nCH3 D5    CH4 D6')
 box(d,(65,230,510,495),'MPU6050 module','SDA → A4\nSCL → A5\nAD0 low → address 0x68\nCommon ground')
 box(d,(1250,230,1735,495),'Four servos','Signal wires → assigned pins\nPower → suitable servo supply\nGround → common ground\nNo position feedback to Uno')
 arrow(d,(510,350),(650,350),'I²C');arrow(d,(1110,350),(1250,350),'signal')
 box(d,(230,790,1570,965),'Shared electrical reference','Arduino ground, MPU ground and servo supply ground are connected.\nThe project does not specify servo model, current draw or supply rating.')
 arrow(d,(880,675),(880,790))
 save(im,'08_connections.png')

 im,d=canvas('Fin names and sensor axes','View from above, with the MPU face and operator at the front. Diagram is not to scale.')
 cx,cy=640,580
 d.ellipse((cx-145,cy-145,cx+145,cy+145),fill='#e5e7e8',outline=INK,width=5)
 for r in [(cx-40,cy-330,cx+40,cy-145),(cx-40,cy+145,cx+40,cy+330),(cx-330,cy-40,cx-145,cy+40),(cx+145,cy-40,cx+330,cy+40)]:d.rectangle(r,fill='#6a737a',outline=INK,width=3)
 for pos,txt in [((570,190),'BACK'),((570,925),'FRONT'),((155,560),'LEFT'),((1010,560),'RIGHT')]:d.text(pos,txt,font=font(34,True),fill=INK)
 arrow(d,(cx,cy),(cx-260,cy),'+X left');arrow(d,(cx,cy),(cx,cy+260),'+Z front')
 box(d,(1190,260,1735,750),'MPU mounting frame','+X: vehicle-left\n+Y: down the body\n+Z: forward to operator\n\nModel frame mapping:\n[x, y, z]MPU → [-y, x, z]')
 d.text((350,990),'Operator / MPU face side',font=font(27),fill=GRAY)
 save(im,'09_axes.png')

 im,d=canvas('Which error drives the fins?','The Arduino selects one input source in LIVE mode. Vision and MPU errors are not fused.')
 box(d,(65,205,585,430),'MPU input','Calibrated pitch and roll\nUsed while camera input is inactive')
 box(d,(65,545,585,815),'Vision input','VISION pitch roll\nFresh for less than 500 ms\nStale vision → zero error\nVISION OFF → MPU input')
 box(d,(735,330,1170,685),'LIVE control','Choose input source\nMix pitch and roll\nGain = 1.0\nClamp to 60°–120°')
 box(d,(1320,330,1735,685),'Outputs','Left: 90 + pitch\nFront: 90 + roll\nRight: 90 − pitch\nBack: 90 − roll')
 arrow(d,(585,320),(735,420));arrow(d,(585,650),(735,580));arrow(d,(1170,510),(1320,510))
 d.text((735,850),'BENCH mode bypasses this mixer and accepts SET commands.',font=font(30,True),fill=INK)
 save(im,'10_control.png')

 im,d=canvas('Two angle calculations in the current project','Illustrative calculation using the configured 70° horizontal field of view. No camera measurement is shown.')
 L,T,R,B=200,250,1650,830
 d.line((L,T,L,B,R,B),fill=INK,width=3)
 for deg in range(0,41,10):
  y=B-deg/40*(B-T);d.line((L,y,R,y),fill='#d7dfe5',width=1);d.text((105,y-18),str(deg)+'°',font=font(25),fill=INK)
 for j in range(6):
  f=j/10;x=L+f/.5*(R-L);d.text((x-25,B+20),f'{f:.1f}',font=font(25),fill=INK)
 linear=[];pinhole=[]
 for k in range(101):
  f=k/200;x=L+f/.5*(R-L)
  a=f*70;b=math.degrees(math.atan(2*f*math.tan(math.radians(35))))
  linear.append((x,B-a/40*(B-T)));pinhole.append((x,B-b/40*(B-T)))
 d.line(linear,fill=BLUE,width=6);d.line(pinhole,fill='#9a6330',width=6)
 d.text((850,190),'Browser: linear FOV scaling',font=font(28,True),fill=BLUE)
 d.text((850,230),'Desktop: atan2 with focal length',font=font(28,True),fill='#9a6330')
 d.text((485,935),'Horizontal offset / image width (0 = center; 0.5 = right edge)',font=font(28),fill=INK)
 save(im,'11_angles.png')

 im,d=canvas('Default fin mixing and saturation','Calculated behavior of the current firmware; neutral 90°, gain 1.0 and no roll contribution.')
 L,T,R,B=200,240,1640,850;d.line((L,T,L,B,R,B),fill=INK,width=3)
 for angle in [60,75,90,105,120]:
  y=B-(angle-55)/70*(B-T);d.line((L,y,R,y),fill='#d7dfe5',width=1);d.text((100,y-15),str(angle)+'°',font=font(25),fill=INK)
 for err in [-45,-30,-15,0,15,30,45]:
  x=L+(err+45)/90*(R-L);d.text((x-25,B+15),str(err),font=font(25),fill=INK)
 for s,color,label,y0 in [(1,BLUE,'Left fin',170),(-1,'#9a6330','Right fin',205)]:
  pts=[]
  for err in range(-45,46):
   angle=max(60,min(120,90+s*err));pts.append((L+(err+45)/90*(R-L),B-(angle-55)/70*(B-T)))
  d.line(pts,fill=color,width=6);d.text((1200,y0),label,font=font(28,True),fill=color)
 d.text((590,940),'Pitch error (degrees)',font=font(28),fill=INK)
 save(im,'12_mixing.png')

if __name__=='__main__':make()
