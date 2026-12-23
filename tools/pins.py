import sys,re; sys.path.insert(0,'/tmp/w/so')
from kit import *
s=open('/home/claude/tallow-trail/index.html').read(); L={}
for b in re.findall(r'<div class="row" id="[^"]+" data-state="NY".*?\n    </div>\n',s,re.S):
    i=re.search('id="([^"]+)"',b)[1]; L[i]=dict(st=re.search('data-status="([^"]+)"',b)[1],v='verified-tag">✓' in b)
W,H=1000,1500
def pin(fn,head,sub,items,cta,oil,cols=1):
    s=C.ImageSurface(C.FORMAT_ARGB32,W,H); c=C.Context(s); rgb(c,CR); c.paint(); rgb(c,G); c.rectangle(0,0,W,560); c.fill()
    pan(c,820,505,175,.97,oil,1.3)
    h=text(head,XB,104,CR,860,False,1.03); put(c,h,70+430,70); 
    t=text([sub],BD,38,GO,560,False); put(c,t,70+280,70+h[2]+6)
    y=735; n=len(items); step=min(92,(1290-y)/((n+cols-1)//cols))
    for k,(a,b) in enumerate(items):
        col=k%cols; row=k//cols; x=70+col*440; w=860 if cols==1 else 420
        p=text([a],BD,int(min(44,step*.52)),D,w,False); put(c,p,x+w/2,y+row*step)
        if b: q=text([b],MD,30,(92,108,98),w,False); put(c,q,x+w/2,y+row*step+int(step*.54))
    rgb(c,GO); c.rectangle(0,1350,W,150); c.fill(); q=text([cta],XB,56,D,900); put(c,q,500,1385)
    s.write_to_png(f'/tmp/w/so/{fn}.png')
O=dict(canola=(226,190,70),olive=(120,140,52),tallow=(232,214,176),duck=(236,196,110))
ver=[('Lusardi’s','Upper East Side'),('goodsugar','Upper East Side'),('Isle of Us','Upper East Side'),('Frena','Hell’s Kitchen'),('Blue Park Kitchen','Midtown'),('Motek','Flatiron'),('Rooted','Flatiron'),('COTE','Flatiron'),('Matter','Nolita'),('Ecce','East Village'),('Hearth','East Village'),('Springbone','Greenwich Village'),('4 Charles Prime Rib','West Village'),('Daddies','West Village')]
assert len(ver)==sum(v['v'] for v in L.values()),sum(v['v'] for v in L.values())
pin('pin-verified',['14 seed oil free','restaurants','in NYC'],'All verified in person',ver,'Full list: seedoilfree.io',O['olive'],2)
pin('pin-fries',['NYC fries cooked','in tallow or','duck fat'],'As reported or on the menu',[('Raoul’s, SoHo','Duck fat, reported by The Infatuation'),('Balthazar, SoHo','Beef tallow, reported by Tasting Table'),('Dynamo Room, Midtown','Beef fat, reported by The Infatuation'),('Burgerhead, West Village','Beef tallow, on its own menu'),('Smasha, Long Island City','Beef tallow, on its online menu'),('Berks Bar, Midtown','Duck fat, on the bar menu')],'Full list: seedoilfree.io',O['duck'])
pin('pin-ask',['What to ask','before you','order'],'To avoid seed oils',[('1. What oil is in the fryer?','Canola, soybean and vegetable are seed oils'),('2. What do you sauté and sear with?','Butter, olive oil or a blend?'),('3. What is in the dressing?','Easy to miss, often a blend'),('4. Can you cook mine another way?','Several NYC kitchens told us yes')],'Free cheat sheet: seedoilfree.io',O['canola'])
pin('pin-ues',['Upper East Side','without','seed oils'],'Where to eat on the UES',[('Lusardi’s','Verified in person'),('goodsugar','Verified in person'),('Isle of Us','Verified in person'),('Pil Pil','Confirmed by the restaurant'),('Daily Sprouts Cafe','Confirmed by phone')],'See all: seedoilfree.io',O['olive'])
pin('pin-asked',['What 22 NYC','restaurants','told us'],'We asked what they cook in',[('Keens Steakhouse','Canola oil'),('Loi Estiatorio','Olive oil only, nothing fried'),('Sarabeth’s, Central Park South','Soybean oil blend'),('Red Rooster Harlem','Canola oil'),('Cookshop','Canola in the fryer'),('Wolfgang’s, Park Ave','Olive oil, vegetable oil in the fryer')],'Read every answer: seedoilfree.io',O['canola'])
from PIL import Image
f=['verified','fries','ask','ues','asked']; o=Image.new('RGB',(400*5,600))
for i,x in enumerate(f): o.paste(Image.open(f'pin-{x}.png').convert('RGB').resize((400,600)),(i*400,0))
o.save('pins.jpg')
r=[Image.open(__import__('glob').glob(f'guess-the-oil-1_{k}.png')[0]).convert('RGB').resize((330,587)) for k in ('0087','0321')]
o=Image.new('RGB',(660,587)); [o.paste(x,(i*330,0)) for i,x in enumerate(r)]; o.save('chk.jpg')
