// Orrery WebGL renderer: shader planets, sun, light beams, particles, nebula and bloom.
// World coordinates match the 2D logic (y grows downward); everything is flipped to three.js here.
import * as THREE from 'three';
import {EffectComposer} from './vendor/jsm/postprocessing/EffectComposer.js';
import {RenderPass} from './vendor/jsm/postprocessing/RenderPass.js';
import {UnrealBloomPass} from './vendor/jsm/postprocessing/UnrealBloomPass.js';
import {ShaderPass} from './vendor/jsm/postprocessing/ShaderPass.js';
import {OutputPass} from './vendor/jsm/postprocessing/OutputPass.js';

const NOISE = /* glsl */`
vec3 mod289(vec3 x){return x-floor(x*(1./289.))*289.;}
vec4 mod289(vec4 x){return x-floor(x*(1./289.))*289.;}
vec4 permute(vec4 x){return mod289(((x*34.)+1.)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-.85373472095314*r;}
float snoise(vec3 v){const vec2 C=vec2(1./6.,1./3.);const vec4 D=vec4(0.,.5,1.,2.);
 vec3 i=floor(v+dot(v,C.yyy));vec3 x0=v-i+dot(i,C.xxx);vec3 g=step(x0.yzx,x0.xyz);vec3 l=1.-g;
 vec3 i1=min(g.xyz,l.zxy);vec3 i2=max(g.xyz,l.zxy);vec3 x1=x0-i1+C.xxx;vec3 x2=x0-i2+C.yyy;vec3 x3=x0-D.yyy;
 i=mod289(i);vec4 p=permute(permute(permute(i.z+vec4(0.,i1.z,i2.z,1.))+i.y+vec4(0.,i1.y,i2.y,1.))+i.x+vec4(0.,i1.x,i2.x,1.));
 float n_=.142857142857;vec3 ns=n_*D.wyz-D.xzx;vec4 j=p-49.*floor(p*ns.z*ns.z);vec4 x_=floor(j*ns.z);vec4 y_=floor(j-7.*x_);
 vec4 x=x_*ns.x+ns.yyyy;vec4 y=y_*ns.x+ns.yyyy;vec4 h=1.-abs(x)-abs(y);vec4 b0=vec4(x.xy,y.xy);vec4 b1=vec4(x.zw,y.zw);
 vec4 s0=floor(b0)*2.+1.;vec4 s1=floor(b1)*2.+1.;vec4 sh=-step(h,vec4(0.));vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy;vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
 vec3 p0=vec3(a0.xy,h.x);vec3 p1=vec3(a0.zw,h.y);vec3 p2=vec3(a1.xy,h.z);vec3 p3=vec3(a1.zw,h.w);
 vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));p0*=norm.x;p1*=norm.y;p2*=norm.z;p3*=norm.w;
 vec4 m=max(.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.);m=m*m;
 return 42.*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));}
float fbm(vec3 p){float s=0.,a=.5;for(int i=0;i<5;i++){s+=a*snoise(p);p=p*2.03+vec3(1.7,9.2,3.1);a*=.5;}return s;}
float fbm3(vec3 p){float s=0.,a=.5;for(int i=0;i<3;i++){s+=a*snoise(p);p=p*2.03+vec3(1.7,9.2,3.1);a*=.5;}return s;}
`;
const QUAD_VS = /* glsl */`varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`;

// --- nebula, rendered once into a tiling texture
const NEB_FS = /* glsl */`varying vec2 vUv;${NOISE}
vec3 tor(vec2 uv,float R){float a=uv.x*6.28318,b=uv.y*6.28318;return vec3(cos(a)*R,sin(a)*R+cos(b)*R,sin(b)*R);}
void main(){vec3 p=tor(vUv,.9);
 vec3 w=vec3(fbm(p*1.2+3.),fbm(p*1.2+7.),fbm(p*1.2+11.));
 float n=fbm(p*1.4+w*1.3)*.5+.5,m=fbm(p*2.2-w)*.5+.5,du=fbm(p*3.6+w*2.)*.5+.5,fil=1.-abs(fbm(p*5.+w*3.));
 float den=smoothstep(.5,.95,n)*(1.-smoothstep(.45,.7,du)*.9);
 vec3 c1=vec3(.34,.13,.62),c2=vec3(.04,.34,.52),c3=vec3(.7,.18,.32);
 vec3 col=mix(c1,c2,smoothstep(.3,.7,m));col=mix(col,c3,smoothstep(.62,.88,m));
 vec3 c=col*den*.07+col*pow(den,3.)*.09+col*pow(fil,10.)*den*.08;
 gl_FragColor=vec4(c,1.);}`;

const BG_FS = /* glsl */`uniform sampler2D uNeb;uniform vec2 uRes,uOff;uniform float uT;varying vec2 vUv;
float h21(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
vec3 stars(vec2 px,float sc,float par,float seed,float pw){vec2 q=(px+uOff*par)/sc;vec2 id=floor(q),f=fract(q)-.5;float r=h21(id+seed);
 vec2 o=vec2(h21(id+seed+1.),h21(id+seed+2.))-.5;float d=length(f-o*.75);float b=pow(r,pw)*(.65+.35*sin(uT*.035*(1.+r*4.)+r*60.));
 vec3 c=mix(vec3(.65,.78,1.),vec3(1.,.82,.62),h21(id+seed+3.));return c*b*(smoothstep(.06,0.,d)*1.2+smoothstep(.25,0.,d)*.05);}
void main(){vec2 px=vUv*uRes;vec2 nuv=(px+uOff*.1)/1500.;
 vec3 c=vec3(.004,.005,.012)+texture2D(uNeb,nuv).rgb+texture2D(uNeb,nuv*.47+.31).rgb*.5;
 c+=stars(px,5.,.04,1.,60.)*.6+stars(px,11.,.09,7.,40.)*.9+stars(px,26.,.18,13.,30.)*1.4;
 gl_FragColor=vec4(c,1.);}`;

const SUN_FS = /* glsl */`uniform float uT,uAct,uPulse;uniform vec3 uPC;varying vec2 vUv;${NOISE}
float h1(float n){return fract(sin(n*127.1+.3)*43758.5453);}
void main(){vec2 p=(vUv*2.-1.)*9.;float r=length(p);if(r>8.9){gl_FragColor=vec4(0.);return;}
 float ang=atan(p.y,p.x),ex=r-1.,exo=max(ex,0.),act=uAct;vec3 c=vec3(0.);
 float flash=exp(-uPulse*2.5);
 // photosphere: warped plasma, convection cells, granulation, sunspots, limb darkening
 if(r<1.){vec3 n=vec3(p,sqrt(1.-r*r));float a=uT*.0025,ca=cos(a),sa=sin(a);vec3 q=vec3(ca*n.x+sa*n.z,n.y,-sa*n.x+ca*n.z);
  vec3 w=q*2.6+vec3(fbm(q*1.8+uT*.0015),fbm(q*1.8+7.3),fbm(q*1.8-4.1-uT*.0012))*1.1;
  float big=fbm(w)*.5+.5;float cell=pow(1.-abs(snoise(q*8.+big*2.5+uT*.003)),4.);float gran=fbm3(q*26.+big*3.+uT*.007)*.5+.5;
  float spot=smoothstep(.7,.76,fbm3(q*1.6+vec3(3.1,uT*.0006,0.))*.5+.5);float pen=smoothstep(.64,.71,fbm3(q*1.6+vec3(3.1,uT*.0006,0.))*.5+.5);
  float heat=clamp(big*.6+gran*.35+cell*.45-.15+flash*.25,0.,1.);
  vec3 col=mix(vec3(.42,.05,.005),vec3(1.,.38,.06),smoothstep(.05,.6,heat));col=mix(col,vec3(1.,.78,.45),smoothstep(.62,1.,heat));
  col*=1.-pen*.35-spot*.55;float limb=n.z;col*=.3+.7*pow(limb,.6);col+=vec3(1.,.28,.04)*pow(1.-limb,3.)*.6;
  c=col*.78;}
 // chromosphere rim with spicules
 float spi=fbm3(vec3(cos(ang)*34.,sin(ang)*34.,uT*.012))*.5+.5;
 c+=vec3(1.,.28,.07)*exp(-abs(ex)*(24.-14.*spi))*(.3+.4*spi);
 // prominence loops rising from the limb, each lives and fades on its own cycle
 if(r<2.2)for(int i=0;i<6;i++){float fi=float(i);float life=uT*.0011*(1.+h1(fi)*.7)+h1(fi+3.)*6.2832;float seed=fi*13.+floor(life/6.2832)*7.;
  float amp=pow(max(0.,sin(life)),1.4)*(.55+.45*act);if(amp<.01)continue;
  float ac=h1(seed)*6.2832+uT*.0003,wd=.1+.16*h1(seed+1.),H=(.16+.42*h1(seed+2.))*(.7+.5*act)*(.6+.4*sin(life*.5+1.));
  float d=atan(sin(ang-ac),cos(ang-ac))/wd;if(abs(d)>1.)continue;
  float fil=fbm3(vec3(d*5.,ex*12.,uT*.006+fi*3.))*.5+.5;float y=H*sqrt(1.-d*d)+(fil-.5)*.05;float th=.008+.018*fil+.008*(1.-abs(d));
  float k=exp(-pow((ex-y)/th,2.))+exp(-pow((ex-y*.75)/th,2.))*.5*fil+exp(-pow((ex-y*.45)/(th*1.3),2.))*.3*fil*fil;
  c+=mix(vec3(1.,.2,.05),vec3(1.,.6,.3),fil)*k*amp*step(-.01,ex)*.75;}
 // corona: long breathing streamers
 float st=fbm3(vec3(cos(ang)*2.2,sin(ang)*2.2,exo*.32-uT*.0022))*.5+.5;float st2=fbm3(vec3(cos(ang)*7.,sin(ang)*7.,exo*.8-uT*.0035))*.5+.5;
 float cor=exp(-exo*2.6)*(.2+.9*st*st)+pow(st2,5.)*exp(-exo*.5)*(.35+.6*act);
 c+=vec3(1.,.54,.22)*cor*step(1.,r)*(.32+.16*act+.25*flash)+vec3(1.,.6,.3)*exp(-r*1.05)*.055;
 // magnetic field: dipole lines with charge flowing along them
 float ax=1.5708+.3*sin(uT*.0007),th2=ang-ax,s2=max(sin(th2)*sin(th2),.0005),Lp=r/s2;
 if(r>1.04&&Lp>1.35&&Lp<7.5){float lv=log(Lp)*4.2;float dd=abs(fract(lv+.5)-.5),lw=fwidth(lv);float line=1.-smoothstep(0.,lw*1.3,dd);
  float flow=pow(.5+.5*sin(cos(th2)*18.-uT*(.04+.05*act)+floor(lv+.5)*2.3),6.);
  c+=mix(vec3(1.,.7,.42),vec3(1.,.9,.75),flow)*line*(.035+.22*flow)*(.35+.65*act)*smoothstep(7.5,4.,Lp)*smoothstep(1.04,1.3,r);}
 // shockwave when an agent does something
 float pr=1.+uPulse*1.9,dist=r-pr+snoise(vec3(cos(ang)*3.,sin(ang)*3.,uPulse*.7))*.07*uPulse;
 float ring=exp(-pow(dist/(.03+uPulse*.06),2.))*exp(-uPulse*1.05)*step(1.,r);
 c+=(uPC*.55+vec3(.25,.22,.2))*ring*.55;
 c+=vec3(1.,.82,.62)*exp(-abs(p.y)*30.)*exp(-abs(p.x)*.55)*(.1+.08*flash);
 gl_FragColor=vec4(c,1.);}`;

const PLANET_FS = /* glsl */`uniform vec3 uCol,uAtm,uL,uHitC;uniform float uType,uRot,uTilt,uSeed,uDim,uFresh,uT,uCity,uHit,uGlow,uQS,uRing,uRT,uRR;varying vec2 vUv;${NOISE}
vec3 rotY(vec3 v,float a){float c=cos(a),s=sin(a);return vec3(c*v.x+s*v.z,v.y,-s*v.x+c*v.z);}
void main(){vec2 p=(vUv*2.-1.)*1.45*uQS;float r=length(p);vec3 L=normalize(uL);
 vec3 ringC=vec3(0.);float ringA=0.,front=0.;
 if(uRing>.5){vec2 rp=vec2(cos(uRR)*p.x+sin(uRR)*p.y,-sin(uRR)*p.x+cos(uRR)*p.y);float rr=length(vec2(rp.x,rp.y/uRT));
  if(rr>1.28&&rr<2.3){float bands=.45+.55*(.5+.5*sin(rr*41.+uSeed*5.))*(.6+.4*sin(rr*13.+uSeed));float gap=1.-smoothstep(.035,.0,abs(rr-1.82)-.02);
   ringA=smoothstep(1.28,1.36,rr)*smoothstep(2.3,2.12,rr)*bands*gap*.9;vec2 Lx=normalize(L.xy+1e-4);float sh=(dot(p,Lx)<0.&&abs(p.x*Lx.y-p.y*Lx.x)<1.)?.18:1.;
   ringC=mix(uCol,vec3(.93,.87,.76),.62)*ringA*sh*(.55+.45*uFresh);front=step(0.,rp.y);}}
 float hz=smoothstep(1.45,1.,r);vec3 halo=uAtm*hz*hz*hz*(.04+.35*clamp(dot(normalize(vec3(p,.001)),L)+.35,0.,1.))*(.3+.7*uFresh);
 if(r>=1.){gl_FragColor=vec4((halo+ringC)*uDim,ringA*.9);return;}
 vec3 n=vec3(p,sqrt(max(0.,1.-r*r)));float ct=cos(uTilt),st=sin(uTilt);vec3 nt=vec3(ct*n.x-st*n.y,st*n.x+ct*n.y,n.z);
 vec3 q=rotY(nt,uRot);vec3 s=q+vec3(uSeed,uSeed*.37,uSeed*.71);
 vec3 dark=uCol*.22,light=mix(uCol,vec3(1.,.97,.92),.55);vec3 col;float spec=0.;
 if(uType<.5){float w=fbm(s*1.6);float b=q.y*5.5+w*1.3+uSeed;float band=.5+.5*sin(b*3.14159);
  float fine=fbm(vec3(s.x*5.,s.y*24.,s.z*5.)+w)*.5+.5;float edd=fbm3(vec3(s.x*3.,s.y*9.,s.z*3.)+w*2.)*.5+.5;
  col=mix(dark,uCol,band);col=mix(col,light,smoothstep(.5,.9,fine)*.75);col=mix(col,dark*1.4,smoothstep(.6,.85,edd)*.35);
  vec3 sp=normalize(vec3(.55,-.28,.79));float sd=length((q-sp)*vec3(1.,2.4,1.));float on=step(.45,fract(uSeed*3.7));
  col=mix(col,mix(uCol,vec3(1.,.78,.6),.55),smoothstep(.26,.04,sd)*on);}
 else if(uType<1.5){float h=fbm(s*2.2)*.5+.5;float rid=1.-abs(fbm3(s*5.));float cr=smoothstep(.82,.97,rid);
  col=mix(dark,light,smoothstep(.2,.85,h));col*=1.-cr*.45;col=mix(col,light*1.1,smoothstep(.9,1.,rid)*.3);}
 else if(uType>2.5&&uType<3.5){float cr=1.-abs(fbm3(s*3.5));float ice=fbm(s*2.)*.5+.5;
  col=mix(vec3(.62,.8,.92),vec3(.95,.98,1.),smoothstep(.3,.8,ice));col=mix(col,uCol*.6+vec3(.1,.25,.4),smoothstep(.86,.97,cr)*.8);col=mix(col,vec3(1.),smoothstep(.7,.9,abs(q.y)));spec=.5;}
 else if(uType>3.5&&uType<4.5){float h=fbm(s*2.4)*.5+.5;float cr=smoothstep(.9,.985,1.-abs(fbm3(s*3.2+uT*.0002)));
  col=mix(vec3(.045,.03,.028),vec3(.16,.11,.09),h);col+=vec3(1.,.34,.05)*cr*.55;}
 else if(uType>4.5){float h=fbm(s*1.7)*.5+.5;float dune=.5+.5*sin(q.y*28.+fbm(s*3.)*6.);float can=smoothstep(.86,.97,1.-abs(fbm3(s*3.)));
  col=mix(vec3(.5,.22,.1),vec3(.86,.52,.28),h)*mix(.82,1.1,dune);col=mix(col,vec3(.3,.13,.07),can*.45);col=mix(col,vec3(.95,.9,.85),smoothstep(.82,.93,abs(q.y))*.8);}
 else{float h=fbm(s*1.9)*.5+.5;float land=smoothstep(.52,.555,h);vec3 ocean=mix(uCol*.12,uCol*.55,smoothstep(.3,.52,h));
  vec3 ground=mix(vec3(.28,.26,.18),mix(uCol,vec3(.86,.8,.62),.55),smoothstep(.55,.8,h));col=mix(ocean,ground,land);spec=1.-land;
  vec3 qc=rotY(nt,uRot*1.3+uT*.0004);float cl=fbm(qc*2.6+uSeed+4.)*.5+.5;col=mix(col,vec3(.97),smoothstep(.52,.72,cl)*.92);
  col=mix(col,vec3(.94,.97,1.),smoothstep(.8,.9,abs(q.y)));}
 float d=dot(n,L);float lit=smoothstep(-.1,.5,d)*(.3+.7*max(d,0.));
 vec3 hv=normalize(L+vec3(0.,0.,1.));float sp2=pow(max(dot(n,hv),0.),60.)*spec;
 float fr=pow(1.-n.z,2.6);
 vec3 c=col*(.012+.95*lit)+uAtm*fr*(.05+.9*max(d+.3,0.))+vec3(1.,.95,.85)*sp2*.7;
 float term=exp(-pow((d+.04)*7.,2.));c+=mix(vec3(1.,.42,.12),uAtm,.35)*term*(.05+.22*fr)*(.4+.6*uFresh);
 float night=smoothstep(.06,-.22,d);if(uCity>.01&&night>0.){vec3 cs=q*30.+uSeed*3.;float cn=snoise(cs)*.5+.5,cg=fbm(q*4.+uSeed)*.5+.5;
  float lights=smoothstep(.72,.9,cn)*smoothstep(.42,.62,cg)*(uType>1.5?step(.535,fbm(s*1.9)*.5+.5):1.);
  float fl=.75+.25*sin(uT*.05+cn*40.);c+=vec3(1.,.72,.38)*lights*night*uCity*fl*.9;}
 c+=uHitC*(pow(fr,.7)*.9+.05)*uHit*.6+uHitC*fr*uGlow*.45;
 if(uType>3.5&&uType<4.5){float cr2=smoothstep(.9,.985,1.-abs(fbm3(s*3.2+uT*.0002)));c+=vec3(1.,.3,.04)*cr2*(.35+1.1*smoothstep(.2,-.3,d));}
 c=mix(c,ringC/max(ringA,1e-3),ringA*front);
 float fw=fwidth(r)*1.5;float edge=smoothstep(1.,1.-fw,r);
 gl_FragColor=vec4((c*edge+(halo+uHitC*hz*hz*hz*(uHit*.55+uGlow*.2))*(1.-edge))*uDim,edge);}`;

const BEAM_FS = /* glsl */`uniform vec3 uCol;uniform float uA,uLive,uPulse,uT,uSeed;varying vec2 vUv;${NOISE}
void main(){float u=vUv.x,v=vUv.y;float across=exp(-v*v*3.2),core=exp(-v*v*26.);
 float along=smoothstep(.03,.2,u)*(1.-smoothstep(.86,1.,u)*.85);
 float ray=snoise(vec3(v*4.5+uSeed,u*1.6-uT*.008,uSeed*.3))*.5+.5;ray=mix(.85,.35+1.2*ray*ray,uLive);
 vec3 col=mix(vec3(1.,.78,.5),uCol,smoothstep(.05,.75,u));
 float I=(across*.8+core*1.3*uLive)*along*ray;
 float pul=exp(-pow((u-uPulse)*9.,2.))*uLive*across*(1.-smoothstep(.9,1.,u)*.7);
 gl_FragColor=vec4(col*I*uA+uCol*pul*uA*1.6,1.);}`;

const PTS_VS = /* glsl */`attribute float size;attribute vec4 rgba;uniform float uScale;varying vec4 vC;
void main(){vC=rgba;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);gl_PointSize=max(1.6,size*uScale);}`;
const PTS_FS = /* glsl */`varying vec4 vC;void main(){vec2 d=gl_PointCoord-.5;float r2=dot(d,d)*4.;if(r2>1.)discard;
 float a=exp(-r2*5.)*.75+exp(-r2*45.);gl_FragColor=vec4(vC.rgb*a*vC.a,1.);}`;

const GAS_VS = /* glsl */`attribute float size;attribute vec4 rgba;attribute float seed;uniform float uScale;varying vec4 vC;varying float vS;
void main(){vC=rgba;vS=seed;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);gl_PointSize=max(2.,size*uScale);}`;
const GAS_FS = /* glsl */`uniform float uT;varying vec4 vC;varying float vS;
float hh(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hh(i),hh(i+vec2(1,0)),f.x),mix(hh(i+vec2(0,1)),hh(i+vec2(1,1)),f.x),f.y);}
void main(){vec2 d=gl_PointCoord-.5;float r2=dot(d,d)*4.;if(r2>1.)discard;
 vec2 q=gl_PointCoord*2.6+vS*17.+vec2(uT*.002,-uT*.0015);float n=vn(q)*.55+vn(q*2.1+3.)*.3+vn(q*4.3+7.)*.15;
 float a=exp(-r2*2.6)*(1.-r2)*smoothstep(.25,.75,n+.18*(1.-r2));gl_FragColor=vec4(vC.rgb*a*vC.a,1.);}`;

const POST_FS = /* glsl */`uniform sampler2D tDiffuse;uniform float uT,uKick;uniform vec2 uRes;uniform vec3 uBH;varying vec2 vUv;
float h(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
void main(){vec2 uv=vUv;float hor=1.,ring=0.;
 if(uBH.z>0.){float asp=uRes.x/uRes.y;vec2 dd=(vUv-uBH.xy)*vec2(asp,1.);float r=max(length(dd),1e-5),rh=uBH.z,E=rh*1.9,fall=smoothstep(rh*14.,rh*5.,r);
  uv=uBH.xy+dd*(1.-fall*E*E/(r*r))/vec2(asp,1.);hor=smoothstep(rh*.96,rh*1.06,r);ring=exp(-pow((r-rh*1.32)/(rh*.07),2.));}
 vec2 c=uv-.5;float d=dot(c,c);vec2 off=c*(d*.012+uKick*.006);
 vec3 col=vec3(texture2D(tDiffuse,uv+off).r,texture2D(tDiffuse,uv).g,texture2D(tDiffuse,uv-off).b)*hor+vec3(1.,.82,.6)*ring*.55;c=vUv-.5;d=dot(c,c);
 col*=(1.-smoothstep(.12,.62,d)*(.55-uKick*.2))*(1.+uKick*.12);col+=(h(vUv*uRes+fract(uT*.013)*91.)-.5)*.018;
 gl_FragColor=vec4(col,1.);}`;


// real telescope images placed far away (additive, soft edges)
const DECO_FS = /* glsl */`uniform sampler2D uTex;uniform float uA,uShape;varying vec2 vUv;
void main(){vec2 c=vUv*2.-1.;float m=uShape<.5?smoothstep(1.,.45,length(c)):smoothstep(1.,.62,max(abs(c.x),abs(c.y)))*smoothstep(1.,.2,length(c*vec2(.8,1.)));
 vec3 t=texture2D(uTex,vUv).rgb;t=pow(t,vec3(1.18));gl_FragColor=vec4(t*m*uA,1.);}`;
// accretion disk around the black hole (lensing itself happens in the post pass)
const BHD_FS = /* glsl */`uniform float uT,uA;varying vec2 vUv;${NOISE}
void main(){vec2 p=(vUv*2.-1.)*vec2(1.,3.1);float r=length(p),a=atan(p.y,p.x);
 float inner=.2,outer=1.;if(r<inner*.8||r>outer){gl_FragColor=vec4(0.);return;}
 float x=(r-inner)/(outer-inner);float sw=a+uT*.02/(r*r+.05);
 float streak=fbm3(vec3(cos(sw)*3.,sin(sw)*3.,r*9.))*.5+.5;float band=pow(streak,2.2)*1.6+.25;
 float prof=smoothstep(0.,.07,x)*pow(1.-x,1.6);float dop=1.+.75*cos(a-.35);
 vec3 hot=vec3(1.,.93,.82),warm=vec3(1.,.55,.18),cold=vec3(.7,.25,.08);vec3 col=mix(hot,warm,smoothstep(0.,.35,x));col=mix(col,cold,smoothstep(.35,1.,x));
 gl_FragColor=vec4(col*prof*band*dop*uA*1.35,1.);}`;
// tumbling rocks lit by the sun
const ROCK_VS = /* glsl */`attribute float size;attribute vec4 rgba;attribute float seed;uniform float uScale;varying vec4 vC;varying float vS;varying vec2 vL;
void main(){vC=rgba;vS=seed;vL=normalize(vec2(-position.x,position.y)+1e-4);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);gl_PointSize=max(2.,size*uScale);}`;
const ROCK_FS = /* glsl */`uniform float uT;varying vec4 vC;varying float vS;varying vec2 vL;
float hh(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hh(i),hh(i+vec2(1,0)),f.x),mix(hh(i+vec2(0,1)),hh(i+vec2(1,1)),f.x),f.y);}
void main(){vec2 d=gl_PointCoord-.5;float ang=uT*.004*(fract(vS*7.3)-.5)*2.+vS*6.283;float c=cos(ang),s=sin(ang);vec2 q=vec2(c*d.x-s*d.y,s*d.x+c*d.y);
 float th=atan(q.y,q.x),rr=length(q);float R=.34+.05*sin(th*2.+vS*9.)+.04*sin(th*3.+vS*17.)+.025*sin(th*5.+vS*3.);
 if(rr>R)discard;float z=sqrt(max(0.,1.-(rr/R)*(rr/R)));vec3 n=normalize(vec3(q/R,z));
 vec2 tp=q*9.+vS*31.;float bump=vn(tp)*.6+vn(tp*2.3)*.4;n=normalize(n+vec3(vn(tp+1.7)-.5,vn(tp+5.1)-.5,0.)*.8);
 float crater=smoothstep(.55,.75,vn(q*5.+vS*11.));vec2 Ls=vec2(vL.x*c+vL.y*s,-vL.x*s+vL.y*c);vec3 L=normalize(vec3(Ls.x,-Ls.y,.45));
 float lit=max(dot(n,L),0.);vec3 base=mix(vec3(.42,.38,.34),vec3(.62,.56,.48),bump)*(1.-crater*.35);
 vec3 col=base*(.06+1.05*lit)*vC.rgb;float edge=smoothstep(R,R-.04,rr);gl_FragColor=vec4(col*edge*vC.a,edge*vC.a);}`;

// illustrative deep-sky objects (galaxies, clusters, remnants, pulsar, binary star)
const DSO_FS = /* glsl */`uniform float uKind,uSeed,uRot,uRatio,uArms,uWind,uT,uA;uniform vec3 uC1,uC2;varying vec2 vUv;${NOISE}
float h21(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7))+uSeed*13.)*43758.5453);}
void main(){vec2 p=vUv*2.-1.;float c=cos(uRot),s=sin(uRot);vec2 q=vec2(c*p.x-s*p.y,s*p.x+c*p.y);vec3 col=vec3(0.);float R0=length(p);
 if(uKind<.5){q.y/=uRatio;float r=length(q),a=atan(q.y,q.x);if(r>1.){gl_FragColor=vec4(0.);return;}
  float sp=log(r+.03)*uWind,ph=uArms*(a-sp)+uSeed;float arm=pow(.5+.5*cos(ph),3.);float clump=fbm3(vec3(q*7.,uSeed))*.5+.5;
  float disk=exp(-r*3.4)*smoothstep(1.,.7,r),bulge=exp(-r*r*55.);float dust=smoothstep(.55,.85,.5+.5*cos(ph+.7))*(1.-bulge)*smoothstep(.04,.2,r);
  vec3 armC=mix(uC1,uC2,smoothstep(.05,.45,r));col=uC1*bulge*1.5+armC*disk*(.18+arm*1.25*(.5+clump))*(1.-dust*.75);
  col+=vec3(1.,.42,.62)*smoothstep(.78,.9,clump)*arm*disk*.9;col*=1.1;}
 else if(uKind<1.5){q.y/=uRatio;float r=length(q);col=uC1*(exp(-pow(max(r,1e-3),.5)*5.)*1.6+.5*exp(-r*r*70.))*smoothstep(1.,.6,r);}
 else if(uKind<2.5){float r=R0;vec2 g=vUv*70.,id=floor(g),f=fract(g)-.5;float hsh=h21(id);vec2 jo=(vec2(h21(id+1.7),h21(id+4.3))-.5)*.6;
  float dens=exp(-r*r*5.)*1.1;float st=step(1.-dens*.85,hsh)*exp(-dot(f-jo,f-jo)*55.)*(.4+hsh);col=mix(uC1,uC2,h21(id+9.))*st*1.6+uC1*exp(-r*r*14.)*.35;col*=smoothstep(1.,.75,r);}
 else if(uKind<3.5){float r=R0,a=atan(p.y,p.x);vec3 dir=vec3(cos(a),sin(a),uSeed);float rs=.6+.1*fbm(dir*2.2);
  float fil=pow(1.-abs(snoise(vec3(p*7.,uSeed))),4.);float shell=exp(-pow((r-rs)/.075,2.));
  float mixn=fbm(vec3(p*3.,uSeed+2.))*.5+.5;col=mix(uC1,uC2,mixn)*(shell*(.25+1.6*fil)+exp(-r*r*6.)*.08*fil);col*=smoothstep(1.,.8,r);}
 else if(uKind<4.5){float r=R0,a=atan(p.y,p.x),ba=uT*.05+uSeed;float da=abs(atan(sin(a-ba),cos(a-ba)));da=min(da,3.14159-da);
  float beam=exp(-pow(da/(.05+.1*r),2.))*exp(-r*2.2)*(.6+.4*sin(uT*.4));float neb=(fbm(vec3(p*4.,uSeed+uT*.002))*.5+.5)*exp(-r*r*7.);
  col=vec3(.75,.85,1.)*beam*1.2+uC2*neb*.55+vec3(1.)*exp(-r*r*900.)*2.+uC1*exp(-r*r*60.)*.4;}
 else{float w=uT*.012+uSeed;vec2 a1=.2*vec2(cos(w),sin(w)*uRatio),a2=-a1*.65;float d1=length(p-a1),d2=length(p-a2);
  col=uC1*(exp(-d1*d1*600.)*2.2+exp(-d1*9.)*.35)+uC2*(exp(-d2*d2*900.)*1.8+exp(-d2*11.)*.3);
  float t=clamp(dot(p-a2,a1-a2)/dot(a1-a2,a1-a2),0.,1.);float ds=length(p-mix(a2,a1,t)+vec2(-(a1-a2).y,(a1-a2).x)*.25*sin(t*3.1416));col+=mix(uC2,uC1,t)*exp(-ds*ds*900.)*.6;col*=smoothstep(1.,.6,R0);}
 gl_FragColor=vec4(col*uA,1.);}`;

const rgbCache = new Map();
function rgb(hex){let c=rgbCache.get(hex);if(!c){c=new THREE.Color(hex);rgbCache.set(hex,c)}return c}

export function createFX(canvas){
 const R=new THREE.WebGLRenderer({canvas,antialias:false,powerPreference:'high-performance'});
 R.toneMapping=THREE.ACESFilmicToneMapping;R.toneMappingExposure=1.0;
 const scene=new THREE.Scene(),cam=new THREE.OrthographicCamera(-1,1,1,-1,-100,100);cam.position.z=10;
 const quad=new THREE.PlaneGeometry(1,1);

 // nebula texture
 const nebRT=new THREE.WebGLRenderTarget(1024,1024,{wrapS:THREE.RepeatWrapping,wrapT:THREE.RepeatWrapping,type:THREE.HalfFloatType});
 {const s=new THREE.Scene(),c=new THREE.OrthographicCamera(-.5,.5,.5,-.5,-1,1);s.add(new THREE.Mesh(quad,new THREE.ShaderMaterial({vertexShader:QUAD_VS,fragmentShader:NEB_FS})));
  R.setRenderTarget(nebRT);R.render(s,c);R.setRenderTarget(null)}
 const bgU={uNeb:{value:nebRT.texture},uRes:{value:new THREE.Vector2(1,1)},uOff:{value:new THREE.Vector2()},uT:{value:0}};
 const bg=new THREE.Mesh(quad,new THREE.ShaderMaterial({uniforms:bgU,vertexShader:`varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy*2.,0.,1.);}`,fragmentShader:BG_FS,depthTest:false,depthWrite:false}));
 bg.frustumCulled=false;bg.renderOrder=-10;scene.add(bg);

 const add={blending:THREE.AdditiveBlending,transparent:true,depthTest:false,depthWrite:false};
 const sunU={uT:{value:0},uAct:{value:0},uPulse:{value:9},uPC:{value:new THREE.Color('#ffc76b')}};
 const sun=new THREE.Mesh(quad,new THREE.ShaderMaterial({uniforms:sunU,vertexShader:QUAD_VS,fragmentShader:SUN_FS,...add}));
 sun.scale.set(38*18,38*18,1);sun.renderOrder=6;scene.add(sun);

 // particle buffers: 0 = behind planets, 1 = in front
 const mkPts=(cap,order)=>{const g=new THREE.BufferGeometry();const pos=new Float32Array(cap*3),size=new Float32Array(cap),col=new Float32Array(cap*4);
  g.setAttribute('position',new THREE.BufferAttribute(pos,3).setUsage(THREE.DynamicDrawUsage));g.setAttribute('size',new THREE.BufferAttribute(size,1).setUsage(THREE.DynamicDrawUsage));
  g.setAttribute('rgba',new THREE.BufferAttribute(col,4).setUsage(THREE.DynamicDrawUsage));
  const m=new THREE.Points(g,new THREE.ShaderMaterial({uniforms:{uScale:{value:1}},vertexShader:PTS_VS,fragmentShader:PTS_FS,...add}));m.frustumCulled=false;m.renderOrder=order;scene.add(m);
  return {m,g,pos,size,col,n:0,cap}};
 const P=[mkPts(5000,2),mkPts(9000,5)];
 const gcap=7000,gg=new THREE.BufferGeometry(),gpos=new Float32Array(gcap*3),gsize=new Float32Array(gcap),gcol=new Float32Array(gcap*4),gseed=new Float32Array(gcap);
 gg.setAttribute('position',new THREE.BufferAttribute(gpos,3).setUsage(THREE.DynamicDrawUsage));gg.setAttribute('size',new THREE.BufferAttribute(gsize,1).setUsage(THREE.DynamicDrawUsage));
 gg.setAttribute('rgba',new THREE.BufferAttribute(gcol,4).setUsage(THREE.DynamicDrawUsage));gg.setAttribute('seed',new THREE.BufferAttribute(gseed,1).setUsage(THREE.DynamicDrawUsage));
 const gasU={uScale:{value:1},uT:{value:0}};const gas=new THREE.Points(gg,new THREE.ShaderMaterial({uniforms:gasU,vertexShader:GAS_VS,fragmentShader:GAS_FS,...add}));gas.frustumCulled=false;gas.renderOrder=1;scene.add(gas);let gn=0;
 const lg=new THREE.BufferGeometry(),lcap=14000,lpos=new Float32Array(lcap*6),lcol=new Float32Array(lcap*6);
 lg.setAttribute('position',new THREE.BufferAttribute(lpos,3).setUsage(THREE.DynamicDrawUsage));lg.setAttribute('color',new THREE.BufferAttribute(lcol,3).setUsage(THREE.DynamicDrawUsage));
 const lines=new THREE.LineSegments(lg,new THREE.LineBasicMaterial({vertexColors:true,...add}));lines.frustumCulled=false;lines.renderOrder=5;scene.add(lines);let ln=0;

 const planets=new Map(),beams=new Map(),decos=new Map(),dsos=new Map(),texL=new THREE.TextureLoader();
 const bhDisk=new THREE.Mesh(quad,new THREE.ShaderMaterial({uniforms:{uT:{value:0},uA:{value:1}},vertexShader:QUAD_VS,fragmentShader:BHD_FS,...add}));bhDisk.renderOrder=-4;bhDisk.visible=false;scene.add(bhDisk);let bhOn=false;const bhW=new THREE.Vector3();
 const rcap=900,rgg=new THREE.BufferGeometry(),rpos=new Float32Array(rcap*3),rsize=new Float32Array(rcap),rcol=new Float32Array(rcap*4),rseed=new Float32Array(rcap);
 rgg.setAttribute('position',new THREE.BufferAttribute(rpos,3).setUsage(THREE.DynamicDrawUsage));rgg.setAttribute('size',new THREE.BufferAttribute(rsize,1).setUsage(THREE.DynamicDrawUsage));
 rgg.setAttribute('rgba',new THREE.BufferAttribute(rcol,4).setUsage(THREE.DynamicDrawUsage));rgg.setAttribute('seed',new THREE.BufferAttribute(rseed,1).setUsage(THREE.DynamicDrawUsage));
 const rockU={uScale:{value:1},uT:{value:0}};const rocksM=new THREE.Points(rgg,new THREE.ShaderMaterial({uniforms:rockU,vertexShader:ROCK_VS,fragmentShader:ROCK_FS,transparent:true,depthTest:false,depthWrite:false,blending:THREE.CustomBlending,blendSrc:THREE.OneFactor,blendDst:THREE.OneMinusSrcAlphaFactor}));rocksM.frustumCulled=false;rocksM.renderOrder=2;scene.add(rocksM);let rn=0;
 const planetMat=()=>new THREE.ShaderMaterial({uniforms:{uCol:{value:new THREE.Color()},uAtm:{value:new THREE.Color()},uL:{value:new THREE.Vector3()},uType:{value:0},uRot:{value:0},uTilt:{value:0},uSeed:{value:0},uDim:{value:1},uFresh:{value:1},uT:{value:0},uCity:{value:0},uHit:{value:0},uGlow:{value:0},uHitC:{value:new THREE.Color()},uQS:{value:1},uRing:{value:0},uRT:{value:.3},uRR:{value:0}},
  vertexShader:QUAD_VS,fragmentShader:PLANET_FS,transparent:true,depthTest:false,depthWrite:false,blending:THREE.CustomBlending,blendSrc:THREE.OneFactor,blendDst:THREE.OneMinusSrcAlphaFactor});
 const BN=28;
 const beamGeo=()=>{const g=new THREE.BufferGeometry(),pos=new Float32Array((BN+1)*2*3),uv=new Float32Array((BN+1)*2*2),idx=[];
  for(let i=0;i<=BN;i++){uv.set([i/BN,-1,i/BN,1],i*4);if(i<BN){const a=i*2;idx.push(a,a+1,a+2,a+1,a+3,a+2)}}
  g.setAttribute('position',new THREE.BufferAttribute(pos,3).setUsage(THREE.DynamicDrawUsage));g.setAttribute('uv',new THREE.BufferAttribute(uv,2));g.setIndex(idx);return g};
 const beamMat=()=>new THREE.ShaderMaterial({uniforms:{uCol:{value:new THREE.Color()},uA:{value:1},uLive:{value:0},uPulse:{value:0},uT:{value:0},uSeed:{value:0}},vertexShader:QUAD_VS,fragmentShader:BEAM_FS,...add,side:THREE.DoubleSide});

 const composer=new EffectComposer(R);composer.addPass(new RenderPass(scene,cam));
 const bloomP=new UnrealBloomPass(new THREE.Vector2(256,256),.75,.55,.62);composer.addPass(bloomP);
 const post=new ShaderPass({uniforms:{tDiffuse:{value:null},uT:{value:0},uKick:{value:0},uRes:{value:new THREE.Vector2()},uBH:{value:new THREE.Vector3()}},vertexShader:`varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,fragmentShader:POST_FS});
 composer.addPass(post);composer.addPass(new OutputPass());

 let W=1,H=1,S=1,T=0,HQ=true,DPR=1;
 return {
  resize(w,h,dpr){W=w;H=h;DPR=dpr;const pr=HQ?dpr:Math.min(1,dpr);R.setPixelRatio(pr);R.setSize(w,h,false);composer.setPixelRatio(pr);composer.setSize(w,h);bgU.uRes.value.set(w*pr,h*pr);post.uniforms.uRes.value.set(w*pr,h*pr)},
  setQuality(hq){HQ=hq;bloomP.enabled=hq;this.resize(W,H,DPR)},
  begin(view,dpr,t){S=view.s;T=t;const hw=W/2/S,hh=H/2/S;cam.left=view.x-hw;cam.right=view.x+hw;cam.top=-view.y+hh;cam.bottom=-view.y-hh;cam.updateProjectionMatrix();
   const pr=HQ?dpr:Math.min(1,dpr);bgU.uOff.value.set(view.x*S*pr,-view.y*S*pr);bgU.uT.value=t;sunU.uT.value=t;post.uniforms.uT.value=t;
   for(const p of P){p.n=0;p.m.material.uniforms.uScale.value=S*pr}ln=0;gn=0;rn=0;rockU.uScale.value=S*pr;rockU.uT.value=t;gasU.uScale.value=S*pr;gasU.uT.value=t;bhOn=false;for(const m of decos.values())m.visible=false;for(const m of dsos.values())m.visible=false;
   for(const m of planets.values())m.visible=false;for(const m of beams.values())m.visible=false},
  pt(x,y,size,hex,a,layer){const p=P[layer];if(p.n>=p.cap||a<=.003)return;const i=p.n++,c=rgb(hex);p.pos[i*3]=x;p.pos[i*3+1]=-y;p.pos[i*3+2]=0;p.size[i]=size;p.col.set([c.r,c.g,c.b,a],i*4)},
  gas(x,y,size,r,g,b,a,seed){if(gn>=gcap||a<=.002)return;const i=gn++;gpos[i*3]=x;gpos[i*3+1]=-y;gpos[i*3+2]=0;gsize[i]=size;gcol[i*4]=r;gcol[i*4+1]=g;gcol[i*4+2]=b;gcol[i*4+3]=a;gseed[i]=seed},
  rgbOf(hex){const c=rgb(hex);return [c.r,c.g,c.b]},
  seg(x1,y1,x2,y2,hex,a){if(ln>=lcap||a<=.003)return;const c=rgb(hex),i=ln++;lpos.set([x1,-y1,0,x2,-y2,0],i*6);const r=c.r*a,g=c.g*a,b=c.b*a;lcol.set([r,g,b,r,g,b],i*6)},
  planet(id,o){let m=planets.get(id);if(!m){m=new THREE.Mesh(quad,planetMat());m.renderOrder=3;planets.set(id,m);scene.add(m)}
   m.visible=true;const u=m.material.uniforms,L=Math.max(1,Math.hypot(o.x,o.y)),QS=o.pring?1.62:1,S=(o.dsize||o.size)*2.9*QS,st=o.st||0,th=o.sa||0;m.position.set(o.x,-o.y,0);m.scale.set(S*(1+st),S*(1-st*.55),1);m.rotation.z=th;
   u.uCol.value.copy(rgb(o.col));u.uAtm.value.copy(rgb(o.ptype===4?'#ff7a3a':o.ptype===5?'#e9b48c':o.ptype===3?'#c4ecff':o.atmHex));{const lx=-o.x/L,ly=o.y/L,c=Math.cos(-th),sn=Math.sin(-th);u.uL.value.set(lx*c-ly*sn,lx*sn+ly*c,.55)}u.uCity.value=o.city||0;u.uQS.value=QS;u.uRing.value=o.pring?1:0;u.uRT.value=o.ringT||.3;u.uRR.value=(o.ringR||0)+th;u.uHit.value=o.hit||0;u.uGlow.value=o.glow||0;u.uHitC.value.copy(rgb(o.hitCol||'#ffffff'));u.uType.value=o.ptype;u.uRot.value=o.rot;u.uTilt.value=o.tilt;u.uSeed.value=o.phase*17;
   u.uDim.value=o.dimv;u.uFresh.value=o.fresh;u.uT.value=T},
  beam(id,sx,sy,cx,cy,ex,ey,w0,w1,hex,a,live,pulse,seed){let m=beams.get(id);if(!m){m=new THREE.Mesh(beamGeo(),beamMat());m.frustumCulled=false;m.renderOrder=1;beams.set(id,m);scene.add(m)}
   m.visible=true;const pos=m.geometry.attributes.position.array;
   for(let i=0;i<=BN;i++){const u=i/BN,v=1-u,x=v*v*sx+2*v*u*cx+u*u*ex,y=v*v*sy+2*v*u*cy+u*u*ey,tx=2*v*(cx-sx)+2*u*(ex-cx),ty=2*v*(cy-sy)+2*u*(ey-cy),tl=Math.hypot(tx,ty)||1,nx=-ty/tl,ny=tx/tl,w=w0+(w1-w0)*u;
    pos.set([x+nx*w,-(y+ny*w),0,x-nx*w,-(y-ny*w),0],i*6)}
   m.geometry.attributes.position.needsUpdate=true;const u=m.material.uniforms;u.uCol.value.copy(rgb(hex));u.uA.value=a;u.uLive.value=live;u.uPulse.value=pulse;u.uT.value=T;u.uSeed.value=seed},
  drop(id){for(const map of [planets,beams]){const m=map.get(id);if(m){scene.remove(m);m.geometry!==quad&&m.geometry.dispose();m.material.dispose();map.delete(id)}}},
  kick(k){post.uniforms.uKick.value=k},
  deco(id,url,x,y,w,h,a,shape){let m=decos.get(id);if(!m){const tx=texL.load(url);tx.colorSpace=THREE.SRGBColorSpace;m=new THREE.Mesh(quad,new THREE.ShaderMaterial({uniforms:{uTex:{value:tx},uA:{value:0},uShape:{value:shape||0}},vertexShader:QUAD_VS,fragmentShader:DECO_FS,...add}));m.renderOrder=-6;decos.set(id,m);scene.add(m)}
   m.visible=a>.003;m.position.set(x,-y,0);m.scale.set(w,h,1);m.material.uniforms.uA.value=a},
  blackhole(x,y,rh,a,tilt){bhOn=a>.01;bhW.set(x,-y,rh);bhDisk.visible=bhOn;bhDisk.position.set(x,-y,0);bhDisk.scale.set(rh*10.5,rh*10.5,1);bhDisk.rotation.z=tilt||0;bhDisk.material.uniforms.uA.value=a;bhDisk.material.uniforms.uT.value=T},
  dso(id,d,x,y,w,a){let m=dsos.get(id);if(!m){m=new THREE.Mesh(quad,new THREE.ShaderMaterial({uniforms:{uKind:{value:d.kind},uSeed:{value:d.seed},uRot:{value:d.rot},uRatio:{value:d.ratio},uArms:{value:d.arms},uWind:{value:d.wind},uT:{value:0},uA:{value:0},uC1:{value:new THREE.Color(d.c1)},uC2:{value:new THREE.Color(d.c2)}},vertexShader:QUAD_VS,fragmentShader:DSO_FS,...add}));m.renderOrder=-5;dsos.set(id,m);scene.add(m)}
   m.visible=a>.003;m.position.set(x,-y,0);m.scale.set(w,w,1);m.material.uniforms.uA.value=a;m.material.uniforms.uT.value=T},
  rock(x,y,size,seed,hex,a){if(rn>=rcap||a<=.003)return;const i=rn++,c=rgb(hex);rpos[i*3]=x;rpos[i*3+1]=-y;rpos[i*3+2]=0;rsize[i]=size;rcol[i*4]=c.r;rcol[i*4+1]=c.g;rcol[i*4+2]=c.b;rcol[i*4+3]=a;rseed[i]=seed},
  sunState(act,pulse,hex){sunU.uAct.value=act;sunU.uPulse.value=pulse;if(hex)sunU.uPC.value.copy(rgb(hex))},
  render(){for(const p of P){p.g.setDrawRange(0,p.n);for(const k of ['position','size','rgba'])p.g.attributes[k].needsUpdate=true}
   rgg.setDrawRange(0,rn);for(const k of ['position','size','rgba','seed'])rgg.attributes[k].needsUpdate=true;
   if(bhOn){const sx=(bhW.x-cam.left)/(cam.right-cam.left),sy=(bhW.y-cam.bottom)/(cam.top-cam.bottom);post.uniforms.uBH.value.set(sx,sy,bhW.z/(cam.top-cam.bottom))}else post.uniforms.uBH.value.set(0,0,0);
   gg.setDrawRange(0,gn);for(const k of ['position','size','rgba','seed'])gg.attributes[k].needsUpdate=true;
   lg.setDrawRange(0,ln*2);lg.attributes.position.needsUpdate=true;lg.attributes.color.needsUpdate=true;composer.render()}
 };
}
