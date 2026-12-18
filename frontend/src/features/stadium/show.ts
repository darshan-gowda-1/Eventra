import { installAudience, confetti } from "./atmosphere";
import * as T from "three";
import { vector } from "./layout";

// Screen-space colours below are authored for the final sRGB framebuffer.
const vertexShader = `
varying vec2 v;
void main(){
 v=uv;
 gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
}`;
const noise = `
float hash(vec2 p){
 vec3 q=fract(p.xyx*vec3(.1031,.103,.0973));
 q+=dot(q,q.yzx+33.33);
 return fract((q.x+q.y)*q.z);
}
float grain(vec2 p){
 vec2 i=floor(p),f=fract(p);
 f=f*f*(3.-2.*f);
 return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1)),f.x),f.y);
}`;
const led = `
uniform float t;
uniform float side;
varying vec2 v;
${noise}
void main(){
 vec2 p=(v-.5)*vec2(2.4,1.);
 if(side!=0.)p.x=side*(1.22+v.x*.52);
 float radius=length(p);
 vec2 flow=p*vec2(2.8,5.2)-vec2(.12,.16)*t;
 float n=grain(flow)+.55*grain(flow*2.3+vec2(t*.23,0.))+.24*grain(flow*5.);
 float arc=radius-.334-.012*sin(t*1.8)-.009*(grain(p*32.+t*.6)-.5);
 float corona=abs(arc)+.001;
 vec3 col=vec3(.028,.014,.11);
 float wave=p.y+.15*sin(p.x*4.+t*.79)+.23*(n-.85);
 col+=mix(vec3(.21,.075,1.),vec3(1.,.025,.49),.5+.45*sin(t*.65+p.x*2.6))*pow(n,2.)*exp(-4.7*abs(wave));
 col+=vec3(.96,.25,.67)*exp(-52.*abs(wave))*n;
 col+=vec3(.96,.26,.055)*(.028/corona+1.6*exp(-14.*corona)*n);
 col=mix(vec3(.03,.014,.126)+vec3(.26,.006,.18)*n*.29,col,smoothstep(-.035,.003,arc));
 col+=vec3(1.,.88,.5)*exp(-145.*corona)+vec3(.95,.35,.12)*exp(-26.*abs(arc-.035*grain(p*36.-t)))*grain(p*56.+t*.75);
 col+=step(.997,hash(floor(v*vec2(390.,165.))))*.8;
 // Fade from solar amber to a violet-blue pulse over an eight-bar cue.
 float cue=smoothstep(.12,.91,.5-.5*cos(t*.39));
 vec3 ice=vec3(col.b*.55+col.r*.32,col.g+col.r*.21,col.r*.98+col.b*.63);
 col=mix(col,ice,cue*.85);
 col*=.95+.05*cos(v.y*940.);
 gl_FragColor=vec4(col,1.);
}`;
const floorShader = `
uniform float t;
varying vec2 v;
${noise}
void main(){
 vec2 p=(v-.5)*74.;
 float rough=grain(p*vec2(3.,21.))*.5+grain(p*vec2(8.,46.))*.3+.2*hash(v);
 vec2 grid=abs(fract(p/2.)-.5);
 float seam=smoothstep(.488,.5,max(grid.x,grid.y));
 float hue=.5+.48*cos(.66*p.x+t*.53);
 vec3 col=mix(vec3(.18,.14,.58),vec3(.75,.08,.38),hue);
 float spill=exp(-.032*length(p))*pow(rough*.52+.29,2.);
 spill*=.42+.58*pow(abs(sin(p.x*1.32+.45*rough+t*.24)),5.);
 col=col*spill+vec3(.022,.018,.054)+vec3(.62,.13,.34)*exp(-.42*abs(p.y-11.))*rough;
  // Pools of reflected colour around the footprints of the seating risers.
 vec2 a=abs(p);
 vec2 q=abs(a-vec2(5.7,7.))-vec2(5.,4.4);
 float nearFloor=length(max(q,0.));
 vec2 b=vec2(abs(p.x),abs(p.y-4.))-vec2(5.,4.4);
 float nearPit=length(max(b,0.));
 col+=vec3(.45,.014,.133)*exp(-nearFloor*1.7)*(.46+rough);
 col+=vec3(.59,.23,.06)*exp(-nearPit*1.8)*(.52+rough);
 col+=vec3(.17,.045,.31)*exp(-.078*abs(a.x-17.))*.43;
 gl_FragColor=vec4(col*(1.-.35*seam),1.);
}`;

// One quad per fixture, widened across the view direction to simulate light in haze.
const beamVertex = `
uniform float t;
attribute float fixture;
varying vec2 v;
varying vec3 tint;
void main(){
 float k=fixture;
 float sweep=sin(t*.76+k*.33);
 float bank=sign(k);
 float base=abs(k);
 vec3 origin=vec3(k*1.57,9.75,-13.);
 vec3 direction=vec3(.1*k+sweep*.57,1.,.72+.45*cos(t*.48+k*.76));
 if(mod(base,3.)==0.)direction=vec3(sweep*.75,-.23+.15*cos(.72*t+k),1.);
 if(base>9.){
 origin=vec3(bank*(10.+(base-10.)*.95),1.63,-10.45);
 direction=vec3(bank*(base-11.)*.23+sweep*.43,1.,.24);
 }
 vec3 axis=normalize(direction);
 vec3 right=normalize(cross(cameraPosition-origin,axis));
 float h=uv.y;
 vec3 point=origin+axis*h*32.+right*(uv.x-.5)*(.38+h*9.);
 v=uv;
 float cue=smoothstep(.12,.91,.5-.5*cos(t*.39));
 tint=mod(base,2.)<1.?mix(vec3(.55,.23,1.),vec3(.08,.64,1.),cue):mix(vec3(1.,.22,.08),vec3(.92,.09,1.),cue);
 tint*=.85+.15*sin(2.15*t+base*.52);
 gl_Position=projectionMatrix*modelViewMatrix*vec4(point,1.);
}`;
const beamFragment = `
varying vec2 v;
varying vec3 tint;
void main(){
 float x=abs(v.x-.5);
 float fall=pow(max(0.,1.-v.y),1.5);
 float a=exp(-x*x*104.)*.43+.18*exp(-x*x*18.)+.72*exp(-x*105.);
 gl_FragColor=vec4(tint,a*fall*1.24);
}`;

const particleVertex = `
uniform float t;
uniform float scale;
attribute vec3 seed;
varying vec3 tint;
varying float amount;
void main(){
 vec3 p=position;
 float size;
 if(seed.z<0.){
 // Golden spark fountains, with staggered launches and gravity.
 float age=fract(t*.83+seed.x);
 float peak=3.4+seed.y*2.3;
 p.y+=4.*peak*age*(1.-age);
 p.x+=age*(seed.x-.5)*2.;
 p.z+=age*(seed.y-.5)*1.7;
 tint=vec3(1.,.56+seed.y*.37,.26);
 amount=(1.-age)*smoothstep(.06,.63,.5+.5*sin(t*1.3+abs(p.x)*.54));
 size=4.8;
 }else if(seed.z<.5){
 p.y+=.07*sin(t*2.6+seed.x*43.);
 tint=mix(vec3(.38,.56,1.),vec3(1.,.76,.96),seed.y);
 amount=.17+.83*pow(.5+.5*sin(t*(2.+seed.x)+seed.y*260.),4.);
 size=3.+seed.y*5.;
 }else{
 tint=mix(vec3(.24,.55,1.),vec3(1.,.19,.55),seed.x);
 amount=.72+.24*sin(t*2.+seed.y*8.);
 size=69.;
 }
 vec4 mv=modelViewMatrix*vec4(p,1.);
 gl_Position=projectionMatrix*mv;
 gl_PointSize=clamp(scale*size/max(-mv.z,1.),1.,160.);
}`;
const particleFragment = `
varying vec3 tint;
varying float amount;
void main(){
 vec2 p=gl_PointCoord-.5;
 float r=length(p);
 float halo=exp(-r*9.)+.4*exp(-r*4.)*(1.-smoothstep(.25,.5,r));
 gl_FragColor=vec4(tint*halo+vec3(1.6)*exp(-r*r*620.),amount);
}`;

export function createShow(
  scene: T.Scene,
  invalidate: () => void,
  compact = false,
) {
  const t = { value: 0 },
    scale = { value: 40 };
  installAudience(scene, t, compact);
  confetti(scene, t);
  const additive = {
    transparent: true,
    blending: T.AdditiveBlending,
    depthWrite: false,
  };
  const floor = new T.Mesh(
    new T.PlaneGeometry(74, 74),
    new T.ShaderMaterial({
      uniforms: { t },
      vertexShader,
      fragmentShader: floorShader,
    }),
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -0.104;
  scene.add(floor);
  const standMap = new T.TextureLoader().load("/grandstand.webp", invalidate);
  standMap.wrapS = T.MirroredRepeatWrapping;
  standMap.repeat.set(4, 1);
  standMap.colorSpace = T.SRGBColorSpace;
  const bowl = new T.Mesh(
    new T.CylinderGeometry(39, 28, 20, 128, 1, true),
    new T.MeshBasicMaterial({
      map: standMap,
      side: T.BackSide,
      color: 0xbeb5d9,
      transparent: true,
      opacity: 0.93,
    }),
  );
  bowl.position.y = 9.8;
  scene.add(bowl);
  for (const s of [-1, 0, 1]) {
    const panel = new T.Mesh(
      new T.PlaneGeometry(s ? 4.15 : 18.5, 7.85),
      new T.ShaderMaterial({
        uniforms: { t, side: { value: s } },
        vertexShader,
        fragmentShader: led,
      }),
    );
    panel.position.set(s * 12.35, 5.67, -13.5 + Math.abs(s) * 0.8);
    panel.rotation.y = -s * 0.32;
    scene.add(panel);
  }
  // The DJ booth uses animated level meters synchronized with the LED backdrop.
  const meters = new T.Mesh(
    new T.PlaneGeometry(4.35, 0.81),
    new T.ShaderMaterial({
      vertexShader,
      uniforms: { t },
      fragmentShader: `
 uniform float t;
 varying vec2 v;
 void main(){
 vec2 cell=v*vec2(66.,10.);
 float bar=floor(cell.x);
 float level=.47+.24*sin(bar*.44+t*3.)+.21*cos(t*4.-bar*.27);
 float lit=step(v.y,level)*step(.22,fract(cell.x))*step(.24,fract(cell.y));
 gl_FragColor=vec4(vec3(.04,.018,.08)+mix(vec3(.32,.43,1.),vec3(1.,.13,.55),v.y)*lit,1.);
 }`,
    }),
  );
  meters.position.set(0, 2.06, -11.03);
  scene.add(meters);
  const streams = new T.InstancedBufferGeometry();
  const plane = new T.PlaneGeometry();
  streams.index = plane.index;
  streams.setAttribute("position", plane.attributes.position);
  streams.setAttribute("uv", plane.attributes.uv);
  streams.instanceCount = 26;
  streams.setAttribute(
    "fixture",
    new T.InstancedBufferAttribute(
      Float32Array.from({ length: 26 }, (_, i) => (i < 13 ? i - 13 : i - 12)),
      1,
    ),
  );
  const beams = new T.Mesh(
    streams,
    new T.ShaderMaterial({
      ...additive,
      side: T.DoubleSide,
      uniforms: { t },
      vertexShader: beamVertex,
      fragmentShader: beamFragment,
    }),
  );
  beams.frustumCulled = false;
  scene.add(beams);
  const locations: number[] = [],
    seeds: number[] = [];
  for (let i = 0; i < (compact ? 2200 : 5500); i++) {
    const a = Math.random() * Math.PI * 2,
      h = Math.random() * 14.2,
      r = 27.75 + h * 0.55;
    locations.push(Math.sin(a) * r, h, Math.cos(a) * r);
    seeds.push(Math.random(), Math.random(), 0);
  }
  for (let i = 0; i < (compact ? 650 : 1300); i++) {
    locations.push(
      (i % 2 ? 1 : -1) * (6.9 + (i % 4 < 2 ? 2 : 0)),
      1.52,
      -10.62,
    );
    seeds.push(Math.random(), Math.random(), -1);
  }
  for (let i = -13; i <= 13; i++) {
    if (!i) continue;
    const k = Math.abs(i);
    locations.push(
      ...(k > 9
        ? vector(Math.sign(i) * (10 + (k - 10) * 0.95), 1.68, -10.4)
        : vector(i * 1.57, 9.8, -12.94)
      ).toArray(),
    );
    seeds.push(k % 2, i / 13, 1);
  }
  const points = new T.BufferGeometry();
  points.setAttribute("position", new T.Float32BufferAttribute(locations, 3));
  points.setAttribute("seed", new T.Float32BufferAttribute(seeds, 3));
  const lights = new T.Points(
    points,
    new T.ShaderMaterial({
      ...additive,
      uniforms: { t, scale },
      vertexShader: particleVertex,
      fragmentShader: particleFragment,
    }),
  );
  scene.add(lights);
  return {
    update(time: number, camera: T.PerspectiveCamera, height: number) {
      t.value = time;
      scale.value = height * camera.projectionMatrix.elements[5] * 0.032;
    },
    dispose() {
      standMap.dispose();
    },
  };
}
