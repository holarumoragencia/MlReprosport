"""Diseño de sonido sintetizado (sin samples con derechos) sincronizado con la animación."""
import numpy as np, wave, sys
SR=44100; DUR=10.0; n=int(SR*DUR); t=np.arange(n)/SR
rng=np.random.default_rng(3); out=np.zeros((n,2))
def env(t0,a,d): # ataque/decaimiento exponencial
    x=t-t0; e=np.where(x<0,0,np.where(x<a,x/max(a,1e-4),np.exp(-(x-a)/d))); return e
def add(sig,pan=0.0,g=1.0): out[:,0]+=sig*g*(1-pan); out[:,1]+=sig*g*(1+pan)
def noise_band(lo,hi):
    N=rng.standard_normal(n); F=np.fft.rfft(N); f=np.fft.rfftfreq(n,1/SR); F[(f<lo)|(f>hi)]=0; s=np.fft.irfft(F,n); return s/np.abs(s).max()
air=noise_band(800,9000); low=noise_band(60,600)
def whoosh(t0,d,g=.5,pan=0):
    x=np.clip((t-t0)/d,0,1); e=np.sin(np.pi*x)**2*(t>=t0)*(t<=t0+d); add(air*e*.6+low*e*.4,pan,g)
def boom(t0,g=1.0,f0=110,f1=38):
    x=np.clip(t-t0,0,None); ph=2*np.pi*np.cumsum(f1+(f0-f1)*np.exp(-x*18))/SR
    add(np.sin(ph)*env(t0,.004,.35)+low*env(t0,.002,.08)*.5,0,g)
def kick(t0,g=.5): boom(t0,g,150,48)
def riser(t0,t1,g=.35):
    x=np.clip((t-t0)/(t1-t0),0,1)*(t>=t0)*(t<t1); ph=2*np.pi*np.cumsum(120+700*x**2)/SR
    add((np.sign(np.sin(ph))*.25+np.sin(ph*2.01)*.3)*x**2+air*x**3*.4,0,g)
def rev(t0,t1,g=.4,f0=38,f1=115):
    """Acelerada de motor: fundamental que sube + armónicos con 'pulso' de cilindros."""
    x=np.clip((t-t0)/(t1-t0),0,1); on=(t>=t0)&(t<t1+.12)
    f=f0+(f1-f0)*(1-(1-x)**1.6); ph=2*np.pi*np.cumsum(f)/SR
    sig=sum(np.sin(ph*k+.3*k)*a for k,a in((1,1),(2,.6),(3,.45),(4,.3),(6,.18)))
    sig*=(1+.35*np.sin(ph*.5)); sig=np.tanh(sig*1.6)
    add(sig*on*np.clip((t-t0)/.06,0,1)*np.clip((t1+.12-t)/.12,0,1)*(.5+.5*x),0,g)
def spool(t0,t1,g=.06):
    x=np.clip((t-t0)/(t1-t0),0,1); on=(t>=t0)&(t<t1)
    ph=2*np.pi*np.cumsum(1800+4200*x**1.5)/SR; add(np.sin(ph)*x**2*on,.15,g)
def blowoff(t0,d=.42,g=.35):
    x=np.clip((t-t0)/d,0,1); on=(t>=t0)&(t<t0+d)
    hiss=noise_band(2500,11000); add(hiss*on*np.exp(-x*3.2)*(1-x),-.2,g)
    ph=2*np.pi*np.cumsum(5200-3000*x)/SR; add(np.sin(ph)*on*np.exp(-x*5)*.25,-.2,g)
def tick(t0,g=.18): add(np.sin(2*np.pi*2400*t)*env(t0,.001,.012),.3,g)
def ding(t0,g=.25):
    for f,a in((1320,1),(1980,.5),(2640,.25)): add(np.sin(2*np.pi*f*t)*env(t0,.002,.25)*a,0,g)

whoosh(.15,.6,.35); boom(.25,.35,80,40)
whoosh(.55,.45,.55,-.5); boom(.92,.7)
rev(.95,1.62,.42); spool(1.05,1.62); blowoff(1.72); boom(1.62,1.25,140,34); whoosh(1.55,.5,.4)
whoosh(1.95,.6,.3,.4)
for k in range(14): tick(2.6+k*.05)
boom(3.3,.6); ding(3.3)
for i in range(4): whoosh(3.65+i*.09,.3,.18,-.6+.4*i)
whoosh(4.65,.7,.25)
whoosh(6.85,.5,.4,-.5); rev(6.75,7.2,.25,45,95); boom(7.35,.7); blowoff(7.42,.35,.22)
# base rítmica: bombo a 120 bpm después del golpe principal
for b in np.arange(2.12,DUR-.3,.5): kick(b,.32 if (round((b-2.12)/.5))%2 else .42)
# drone grave de motor
x=t; drone=(np.sin(2*np.pi*41*x+2*np.sin(2*np.pi*.7*x))*.5+np.sin(2*np.pi*82.3*x)*.2)*np.clip((t-1.62)/.3,0,1)*np.clip((DUR-t)/.6,0,1)
add(drone,0,.18)
out*=np.clip(t/.02,0,1)[:,None]*np.clip((DUR-t)/.25,0,1)[:,None]
out=np.tanh(out*1.1); out/=np.abs(out).max()/0.89
with wave.open(sys.argv[1],'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((out*32767).astype('<i2').tobytes())
