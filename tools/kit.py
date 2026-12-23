import cairocffi as C, numpy as np, math, subprocess, wave, random
from PIL import Image, ImageDraw, ImageFont
F=lambda n,s:ImageFont.truetype(f'/usr/share/fonts/opentype/inter/{n}.otf',s)
XB,BD,MD='InterDisplay-ExtraBold','Inter-Bold','Inter-Medium'
G,CR,D,GO=(47,79,56),(250,247,240),(36,48,42),(201,162,75)
def text(lines,font,size,col,maxw,center=True,lh=1.08):
    while True:
        f=F(font,size); d=ImageDraw.Draw(Image.new('L',(1,1)))
        if max(d.textlength(l,font=f) for l in lines)<=maxw: break
        size-=4
    h=int(size*lh); im=Image.new('RGBA',(maxw,h*len(lines)+int(size*.3)),(0,0,0,0)); d=ImageDraw.Draw(im)
    for i,l in enumerate(lines):
        x=(maxw-d.textlength(l,font=f))/2 if center else 0
        d.text((x,i*h),l,font=f,fill=col+(255,))
    a=np.asarray(im).astype(np.uint16); al=a[...,3:4]
    b=np.concatenate([a[...,2:3]*al//255,a[...,1:2]*al//255,a[...,0:1]*al//255,al],2).astype(np.uint8).copy()
    s=C.ImageSurface.create_for_data(bytearray(b.tobytes()),C.FORMAT_ARGB32,im.width,im.height,im.width*4)
    return s,im.width,im.height
def put(c,t,cx,y,scale=1,alpha=1):
    s,w,h=t; c.save(); c.translate(cx,y+h/2); c.scale(scale,scale); c.set_source_surface(s,-w/2,-h/2); c.paint_with_alpha(alpha); c.restore()
def rgb(c,col,a=1): c.set_source_rgba(*[v/255 for v in col],a)
def pan(c,cx,cy,R,fill,oil,t,q=None):
    # handle
    c.save(); c.translate(cx,cy); c.rotate(math.radians(38)); rgb(c,(28,32,30))
    x0,y0,w,h,r=R*.95,-R*.13,R*1.25,R*.26,R*.12
    c.new_path(); c.arc(x0+w-r,y0+r,r,-math.pi/2,0); c.arc(x0+w-r,y0+h-r,r,0,math.pi/2); c.line_to(x0,y0+h); c.line_to(x0,y0); c.close_path(); c.fill()
    c.restore()
    rgb(c,(28,32,30)); c.arc(cx,cy,R*1.08,0,7); c.fill()
    rgb(c,(52,58,55)); c.arc(cx,cy,R,0,7); c.fill()
    if fill>0:
        r=R*.95*fill; c.new_path()
        for i in range(73):
            a=i*math.pi*2/72; w=1+.018*math.sin(3*a+t*2.2)+.012*math.sin(5*a-t*3)
            c.line_to(cx+min(r*w,R*.97)*math.cos(a),cy+min(r*w,R*.97)*math.sin(a))
        g=C.RadialGradient(cx-r*.3,cy-r*.35,r*.05,cx,cy,r*1.05)
        hi=[min(255,v+38) for v in oil]; g.add_color_stop_rgba(0,*[v/255 for v in hi],1); g.add_color_stop_rgba(1,*[v/255 for v in oil],1)
        c.set_source(g); c.close_path(); c.fill()
        rn=random.Random(4)
        for i in range(26):
            a=rn.random()*6.283; d=rn.random()**.5*r*.88; ph=(t*(.8+rn.random())+rn.random())%1
            c.arc(cx+d*math.cos(a),cy+d*math.sin(a),3+15*ph*rn.random(),0,7); rgb(c,(255,255,255),.42*(1-ph)); c.set_line_width(3); c.stroke()
        c.set_line_cap(C.LINE_CAP_ROUND); c.set_line_width(R*.035); rgb(c,(255,255,255),.33); c.arc(cx,cy,r*.84,math.radians(200),math.radians(238)); c.stroke()
