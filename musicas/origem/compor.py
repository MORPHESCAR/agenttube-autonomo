"""Trilhas originais do canal Mentes Inspiradoras. Composição própria, tocada com amostras CC0 (VSCO 2 CE) e um pad sintetizado aqui.
uso: python compor.py [nome]"""
import glob, os, re, sys
import numpy as np, soundfile as sf
from functools import lru_cache
from scipy.signal import butter, sosfilt, sosfiltfilt, fftconvolve, resample_poly
SR=44100; V=os.path.join(os.path.dirname(os.path.abspath(__file__)),'src','vsco'); PC={'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}
def nota(s):
    m=re.fullmatch(r'([A-G])([#b]?)(-?\d)',s); return PC[m[1]]+{'#':1,'b':-1,'':0}[m[2]]+12*(int(m[3])+1)      # C4 = 60
def _mapa(padrao, rx):
    d={}
    for f in glob.glob(os.path.join(V,padrao)):
        m=re.search(rx,os.path.basename(f))
        if m: d[nota(m[1])+12]=f                                                       # a biblioteca chama o dó central de C3
    return d
PIANO={21+2*int(re.search(r'_(\d+)\.wav',f)[1]) - (1 if f.endswith('_044.wav') else 0):f for f in glob.glob(os.path.join(V,'Keys/Upright Piano/Player_dyn2_rr1_*.wav'))}
CELLO=_mapa('Strings/Cello Section/susvib/*_v1_1.wav',r'susvib_([A-G]#?\d)_'); VIOLA=_mapa('Strings/Viola Section/susvib/*_v1_1.wav',r'susvib_([A-G]#?\d)_')
VIOL=_mapa('Strings/Violin Section/susVib/*_v1.wav',r'susVib_([A-G]#?\d)_'); BAIXO=_mapa('Strings/Solo Contrabass/SusVib/*_v1_rr1.wav',r'SusVib_([A-G]#?\d)_')
HARPA={k-12:f for k,f in _mapa('Strings/Harp/*.wav',r'KSHarp_([A-G]#?\d)_').items()}
def filtro(x,f,tipo,o=2): return sosfilt(butter(o,f,tipo,fs=SR,output='sos'),x,axis=0)
@lru_cache(None)
def amostra(f,passo,corta):
    x,r=sf.read(f,always_2d=True); x=np.repeat(x,2,1) if x.shape[1]==1 else x[:,:2]
    if r!=SR: x=resample_poly(x,SR,r,axis=0)
    e=np.abs(x).max(1); i=int(np.argmax(e>e.max()*0.06)); x=x[max(0,i-int(.004*SR)):]     # tira o silêncio do começo
    if passo:
        k=2**(passo/12); t=np.arange(0,len(x)-1,k); a=np.floor(t).astype(int); fr=(t-a)[:,None]; x=x[a]*(1-fr)+x[np.minimum(a+1,len(x)-1)]*fr
    if corta: x=filtro(x,abs(corta),'low',5 if corta<0 else 2)
    x=filtro(x,28,'high')
    n=int(.5*SR); return x/ (np.sqrt((x[int(.05*SR):int(.05*SR)+n]**2).mean())+1e-9)*0.05   # mesmo volume em toda a extensão
def pega(m,nota_): k=min(m,key=lambda q:abs(q-nota_)); return m[k],nota_-k
class Pista:
    def __init__(s,seg): s.b=np.zeros((int(seg*SR),2),np.float64)
    def soma(s,t,x,pan=0.,g=1.):
        i=int(t*SR); 
        if i<0 or i>=len(s.b): return
        n=min(len(x),len(s.b)-i); a=(pan+1)*np.pi/4; s.b[i:i+n]+=x[:n]*g*np.array([np.cos(a),np.sin(a)])*2**.5
def env(n,at,rel):
    e=np.ones(n); a=min(int(at*SR),n//2); r=min(int(rel*SR),n//2); e[:a]=.5-.5*np.cos(np.pi*np.arange(a)/a) if a else 1; e[n-r:]*=.5+.5*np.cos(np.pi*np.arange(r)/r); return e[:,None]
def toca(p,m,t,dur,n,vel,at,rel,corta=0,pan=0.):
    f,ps=pega(m,n); x=amostra(f,ps,corta); k=min(len(x),int((dur+rel)*SR)); p.soma(t,x[:k]*env(k,at,rel),pan,vel)
def quente(n): return -round(max(230,min(2600,2.4*440*2**((n-69)/12))))                # corta harmônicos altos das cordas graves
def pad(p,t,dur,n,g,rng,brilho):
    k=int((dur+3)*SR); T=np.arange(k)/SR; f=440*2**((n-69)/12); x=np.zeros((k,2))
    for d in (-5,0,5.5):                                                               # três vozes levemente desafinadas entre si
        for h in range(1,7):
            if f*h>5000: break
            a=1/h**(2.0-brilho); fase=rng.random()*6.28; lfo=1+.18*np.sin(2*np.pi*(.07+.03*rng.random())*T+rng.random()*6.28)
            s=a*lfo*np.sin(2*np.pi*f*h*2**(d/1200)*T+fase); q=.5+d/16; x[:,0]+=s*(1-q); x[:,1]+=s*q
    p.soma(t,x*env(k,2.4,2.8)*.012,0,g)
def sala(rng,seg=4.2):
    n=int(seg*SR); T=np.arange(n)/SR; r=rng.standard_normal((n,2))*np.exp(-T*6.9/seg)[:,None]; r=filtro(filtro(r,5200,'low',1),220,'high',1)
    r[:int(.03*SR)]*=np.linspace(0,1,int(.03*SR))[:,None]; return r/np.sqrt((r**2).sum(0))
ACORDES={}
def ac(txt):                                                                          # "D3 A3 D4 F#4 A4": baixo + vozes
    return [nota(x) for x in txt.split()]
from musicas import MUSICAS
def render(nome):
    M=MUSICAS[nome]; rng=np.random.default_rng(M['semente']); bt=60/M['bpm']; comp=M['compasso']; seg=sum(len(M['partes'][s[0]]['acordes']) for s in M['forma'])*comp*bt+9
    P={k:Pista(seg) for k in ('piano','cordas','pad','harpa','baixo')}; t0=1.0
    for ns,(sec,cam) in enumerate(M['forma']):
        S=M['partes'][sec]; A=[ac(a) for a in S['acordes']]; nb=len(A)
        # junta compassos iguais, para as cordas não rearticularem o mesmo acorde
        i=0
        while i<nb:
            j=i
            while j+1<nb and A[j+1]==A[i] and (j-i)<2: j+=1
            t=t0+i*comp*bt; d=(j-i+1)*comp*bt; b,*v=A[i]; onda=.82+.18*np.sin(np.pi*(i+.5)/nb)
            for n in v: pad(P['pad'],t-.8,d,n,cam.get('pad',1)*onda,rng,M.get('brilho',0))
            pad(P['pad'],t-.8,d,b,cam.get('pad',1)*.9*onda,rng,-.4)
            if cam.get('cordas'):
                g=cam['cordas']*onda
                toca(P['cordas'],CELLO,t-.35,d,b if b>=40 else b+12,.8*g,1.3,1.8,quente(b if b>=40 else b+12),.35)
                for q,n in enumerate(v): toca(P['cordas'],VIOLA if n<67 else VIOL,t-.35+rng.random()*.05,d,n,.55*g,1.5,1.9,quente(n),(-.45,-.2,.1,.3,-.35)[q%5])
            if cam.get('baixo'):
                x=b if b<45 else b-12; toca(P['baixo'],BAIXO,t-.1,d*.92,x,cam['baixo'],.5,1.2,-170,.1)
            i=j+1
        for i,a in enumerate(A):
            t=t0+i*comp*bt; b,*v=a
            if cam.get('arpejo'):
                pat=M['arpejo'][(ns+i)%len(M['arpejo'])]; vz=[b,*v]
                for q,(pos,idx) in enumerate(pat):
                    n=vz[min(idx,len(vz)-1)]; vel=cam['arpejo']*(1.0 if q==0 else .62+.12*rng.random())*(.94+.06*np.sin(i))
                    toca(P['piano'],PIANO,t+pos*bt+rng.normal(0,.009),comp*bt*1.5,n,vel,.002,1.4,M['feltro'],-.25+(n-48)/90)
            if cam.get('harpa') and i%2==0:
                for q,n in enumerate(v+[v[0]+12]): toca(P['harpa'],HARPA,t+comp*bt/2+q*.5*bt+rng.normal(0,.008),4,n+(12 if n<62 else 0),cam['harpa']*(.8-.08*q),.002,1.5,4200,.4)
        if cam.get('melodia'):
            inst=cam.get('voz','piano'); oit=cam.get('oitava',0)
            for pos,dur,n in S['melodia'][cam.get('var',0)]:
                n=nota(n)+12*oit; t=t0+pos*bt; g=cam['melodia']*(.9+.12*rng.random())
                if inst=='piano':
                    toca(P['piano'],PIANO,t+rng.normal(0,.01),max(dur*bt*1.25,1.6),n,g*1.25,.002,1.6,M['feltro']*1.25,.05)
                    if cam.get('dobra'): toca(P['piano'],PIANO,t+.012,max(dur*bt,1.4),n-12,g*.5,.002,1.4,M['feltro'],-.05)
                else: toca(P['cordas'],CELLO,t-.15,dur*bt+.15,n,g*1.1,.35,.7,quente(n)*1.4,.15)
        t0+=nb*comp*bt
    # acorde final
    b,*v=ac(M['fim']); 
    for q,n in enumerate([b,*v]): toca(P['piano'],PIANO,t0+q*.09,7,n,.55,.002,3,M['feltro'],-.2+q*.1); pad(P['pad'],t0-.8,4,n,.8,rng,0)
    mix=sum(P[k].b*g for k,g in M['mesa'].items()); [sf.write(f'saida/_{nome}_{k}.wav',P[k].b,SR,subtype='FLOAT') for k in P]; envio=sum(P[k].b*g for k,g in M['sala'].items()); ir=sala(rng)
    rev=np.stack([fftconvolve(envio[:,c],ir[:,c])[:len(mix)] for c in (0,1)],1); y=mix+rev
    y=filtro(y,32,'high'); y=y-.35*(sosfilt(butter(1,[1500,3800],'band',fs=SR,output='sos'),y,axis=0))      # abre espaço para a voz da narração
    e=np.ones(len(y)); r=int(6*SR); e[-r:]=.5+.5*np.cos(np.pi*np.arange(r)/r); e[:int(.6*SR)]=np.linspace(0,1,int(.6*SR)); y*=e[:,None]
    return y/np.abs(y).max()*.8, P
if __name__=='__main__':
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    for nome in sys.argv[1:] or MUSICAS:
        y,P=render(nome); sf.write(f'saida/{nome}.wav',y,SR,subtype='PCM_24'); print(nome,round(len(y)/SR),'s',{k:round(20*np.log10(np.sqrt((p.b**2).mean())+1e-9),1) for k,p in P.items()})
