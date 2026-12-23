import sys; sys.path.insert(0,'/tmp/w/so')
from kit import *
W,H,FPS=1080,1920,30
OIL={'canola':(226,190,70),'soy':(214,160,64),'olive':(120,140,52),'tallow':(232,214,176),'duck':(236,196,110)}
def make(name,hook,rounds,endlines,cta):
    R=3.9; first=3.9; END=2.6; dur=R*len(rounds)+END; N=int(dur*FPS)
    hk=text(hook,XB,66,GO,920); L=[]
    for r in rounds:
        L.append(dict(n=text(r['name'],XB,132,CR,940),w=text([r['where']],MD,46,(200,212,203),900),a=text(r['ans'],XB,112,D,560),s=text(r['src'],MD,44,CR,900),o=OIL[r['oil']]))
    nums=[text([str(k)],XB,300,CR,400) for k in (3,2,1)]
    e1=text(endlines,XB,118,CR,940); e2=text([cta],XB,84,GO,940); e3=text(['Free. No paid placement.'],MD,46,CR,900)
    out=f'/tmp/w/so/{name}.mp4'
    p=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgra','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i',f'/tmp/w/so/{name}.wav','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-movflags','+faststart','-shortest',out],stdin=subprocess.PIPE)
    # audio
    sr=44100; n=int(dur*sr); rng=np.random.default_rng(1); nz=rng.normal(0,1,n); nz=np.diff(nz,prepend=0); au=nz*.012
    tt=np.arange(n)/sr
    def add(t0,f,d,v,dec):
        i=int(t0*sr); m=min(int(d*sr),n-i); x=np.arange(m)/sr; au[i:i+m]+=v*np.sin(6.2832*f*x)*np.exp(-x*dec)
    for k in range(len(rounds)):
        b=k*R
        for j in range(3): add(b+j*.62,880,.12,.28,38)
        rv=b+1.86; add(rv,523,.5,.26,7); add(rv+.07,784,.6,.24,6)
        i=int(rv*sr); m=int(.9*sr); m=min(m,n-i); au[i:i+m]+=nz[i:i+m]*.10*np.exp(-np.arange(m)/sr*4)
    add(R*len(rounds),392,.8,.22,4); add(R*len(rounds)+.1,523,.8,.22,4)
    w=wave.open(f'/tmp/w/so/{name}.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(au,-1,1)*32000).astype('<i2').tobytes()); w.close()
    p.kill(); p=subprocess.Popen(p.args,stdin=subprocess.PIPE)
    for i in range(N):
        t=i/FPS; s=C.ImageSurface(C.FORMAT_ARGB32,W,H); c=C.Context(s); rgb(c,G); c.paint()
        k=int(t/R)
        if k<len(rounds):
            u=t-k*R; q=L[k]
            put(c,hk,540,235)
            put(c,q['n'],540,335,1+.05*max(0,1-u/.18)); nb=335+q['n'][2]; put(c,q['w'],540,nb+4)
            cy=1085; rev=1.86
            if u<rev:
                pan(c,540,cy,302,.25+.72*u/rev,(128,136,130),t); j=min(2,int(u/.62)); v=u-j*.62
                put(c,nums[j],540,cy-190,1+.35*max(0,1-v/.16))
            else:
                v=u-rev; pan(c,540,cy,302*(1+.06*max(0,1-v/.2)),.97,q['o'],t)
                put(c,q['a'],540,cy-q['a'][2]/2+8,1+.3*max(0,1-v/.16)); put(c,q['s'],540,1432,1,min(1,v/.25))
            for m in range(len(rounds)):
                rgb(c,GO if m<=k else CR,1 if m<=k else .3); c.arc(540+(m-(len(rounds)-1)/2)*44,190,9,0,7); c.fill()
        else:
            u=t-len(rounds)*R; put(c,e1,540,520,1+.06*max(0,1-u/.18)); y=520+e1[2]+50; put(c,e2,540,y,1,min(1,u/.3)); put(c,e3,540,y+130,1,min(1,u/.3))
        p.stdin.write(bytes(s.get_data()))
        if i in [0,int(1.0*FPS),int(2.9*FPS),int((R+2.9)*FPS),int((2*R+2.9)*FPS),N-5]: s.write_to_png(f'/tmp/w/so/{name}_{i:04d}.png')
    p.stdin.close(); p.wait(); print(name,dur)
make('guess-the-oil-1',['What do they cook with?'],[
 dict(name=['Keens','Steakhouse'],where='Midtown',oil='canola',ans=['Canola','oil'],src=['They told us by email.','They did not say which dishes.']),
 dict(name=['Sarabeth’s'],where='Central Park South',oil='soy',ans=['Soybean','oil blend'],src=['For fries, sauté and salad dressing.','They can sauté with other oils. Ask.']),
 dict(name=['Loi','Estiatorio'],where='West 58th Street',oil='olive',ans=['Olive oil.','Only.'],src=['And they do not fry anything.','They told us by email.'])],
 ['Who picks','where you eat?','Send them this.'],'seedoilfree.io')
make('guess-the-fries-1',['What are the fries cooked in?'],[
 dict(name=['Raoul’s'],where='SoHo',oil='duck',ans=['Duck','fat'],src=['Reported by The Infatuation.','Covers the fries only.']),
 dict(name=['Cookshop'],where='Chelsea',oil='canola',ans=['Canola','oil'],src=['They told us by email.','Ask about other dishes.']),
 dict(name=['Balthazar'],where='SoHo',oil='tallow',ans=['Beef','tallow'],src=['Reported by Tasting Table.','Covers the fries only.'])],
 ['Know someone','who orders fries','for the table?'],'seedoilfree.io')
