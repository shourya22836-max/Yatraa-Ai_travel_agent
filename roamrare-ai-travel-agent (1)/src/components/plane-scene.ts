import * as THREE from "three";

/* Low-poly, theme-coloured 3D scenes. Loaded lazily so the homepage stays fast. */
const COLORS = { cream:"#fbfaf3", green:"#2c7154", sage:"#9cbb8d", glass:"#253e32", cloud:"#ffffff", globe:"#d8e6cf", land:"#a9c49a" };
type Pair = [number, number];

function makeRenderer(canvas:HTMLCanvasElement,width:number,height:number) {
  const renderer=new THREE.WebGLRenderer({canvas,alpha:true,antialias:true,powerPreference:"low-power"});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));
  renderer.setSize(width,height,false);
  renderer.outputColorSpace=THREE.SRGBColorSpace;
  renderer.setClearColor(0x000000,0);
  return renderer;
}
function addLights(scene:THREE.Scene) {
  scene.add(new THREE.HemisphereLight("#ffffff","#d9e6d3",1.55));
  const sun=new THREE.DirectionalLight("#fff3dc",2.3);
  sun.position.set(4,7,8);
  scene.add(sun);
  const rim=new THREE.DirectionalLight("#e6e1f3",.8);
  rim.position.set(-6,-2,-4);
  scene.add(rim);
}
function disposeAll(scene:THREE.Scene,renderer:THREE.WebGLRenderer) {
  scene.traverse((object)=>{
    const mesh=object as THREE.Mesh;
    mesh.geometry?.dispose();
    const material=mesh.material;
    if(Array.isArray(material)) material.forEach((m)=>m.dispose()); else material?.dispose();
  });
  renderer.dispose();
  renderer.forceContextLoss();
}
function extrude(points:Pair[],depth:number) {
  const shape=new THREE.Shape();
  shape.moveTo(...points[0]);
  points.slice(1).forEach((p)=>shape.lineTo(...p));
  shape.closePath();
  const geometry=new THREE.ExtrudeGeometry(shape,{depth,bevelEnabled:true,bevelThickness:.015,bevelSize:.015,bevelSegments:2,curveSegments:4});
  geometry.translate(0,0,-depth/2);
  return geometry;
}

/** A friendly airliner. The returned group flies toward its local +Z axis. */
export function buildPlane() {
  const cream=new THREE.MeshStandardMaterial({color:COLORS.cream,roughness:.38,metalness:.06});
  const green=new THREE.MeshStandardMaterial({color:COLORS.green,roughness:.48,metalness:.04});
  const sage=new THREE.MeshStandardMaterial({color:COLORS.sage,roughness:.6});
  const glass=new THREE.MeshStandardMaterial({color:COLORS.glass,roughness:.12,metalness:.35});
  const model=new THREE.Group();
  const fuselage=new THREE.Mesh(new THREE.CapsuleGeometry(.3,1.75,10,24),cream);
  fuselage.rotation.z=Math.PI/2;
  model.add(fuselage);
  const stripe=new THREE.Mesh(new THREE.CylinderGeometry(.306,.306,.12,32,1,true),green);
  stripe.rotation.z=Math.PI/2;
  stripe.position.x=-.5;
  model.add(stripe);
  const cockpit=new THREE.Mesh(new THREE.SphereGeometry(.2,20,14),glass);
  cockpit.scale.set(1.35,.62,.95);
  cockpit.position.set(.98,.15,0);
  model.add(cockpit);
  const windowGeometry=new THREE.SphereGeometry(.045,10,8);
  for(let i=0;i<6;i++) for(const side of [1,-1]) {
    const pane=new THREE.Mesh(windowGeometry,glass);
    pane.position.set(.62-i*.22,.09,side*.286);
    pane.scale.set(1,1,.5);
    model.add(pane);
  }
  const wing=new THREE.Mesh(extrude([[.45,0],[-.15,1.6],[-.48,1.6],[-.34,0],[-.48,-1.6],[-.15,-1.6]],.06),green);
  wing.rotation.x=Math.PI/2;
  wing.position.set(.05,-.1,0);
  model.add(wing);
  const fin=new THREE.Mesh(extrude([[-.6,.12],[-.98,.82],[-1.18,.82],[-1.1,.1]],.05),green);
  model.add(fin);
  const stabiliser=new THREE.Mesh(extrude([[-.74,0],[-1,.6],[-1.16,.6],[-1.08,0],[-1.16,-.6],[-1,-.6]],.04),sage);
  stabiliser.rotation.x=Math.PI/2;
  stabiliser.position.y=.06;
  model.add(stabiliser);
  const engineGeometry=new THREE.CylinderGeometry(.12,.14,.44,20);
  const intakeGeometry=new THREE.CylinderGeometry(.1,.1,.03,20);
  for(const side of [1,-1]) {
    const engine=new THREE.Mesh(engineGeometry,cream);
    engine.rotation.z=Math.PI/2;
    engine.position.set(.12,-.25,side*.66);
    model.add(engine);
    const intake=new THREE.Mesh(intakeGeometry,green);
    intake.rotation.z=Math.PI/2;
    intake.position.set(.35,-.25,side*.66);
    model.add(intake);
  }
  model.rotation.y=-Math.PI/2; // model +X (nose) → group +Z
  const plane=new THREE.Group();
  plane.add(model);
  return plane;
}
function buildCloud(opacity=.92) {
  const material=new THREE.MeshStandardMaterial({color:COLORS.cloud,roughness:1,flatShading:true,transparent:true,opacity});
  const geometry=new THREE.IcosahedronGeometry(1,1);
  const cloud=new THREE.Group();
  for(const [x,y,z,s] of [[0,0,0,1],[.9,-.15,.1,.75],[-.85,-.2,0,.7],[.35,.45,-.1,.7],[-.3,.35,.15,.6]]) {
    const puff=new THREE.Mesh(geometry,material);
    puff.position.set(x,y,z);
    puff.scale.setScalar(s);
    cloud.add(puff);
  }
  return {cloud,material};
}

/** Soft contrail puffs from both engines. */
class Contrail {
  private mesh:THREE.InstancedMesh;
  private puffs:{p:THREE.Vector3;v:THREE.Vector3;born:number}[]=[];
  private dummy=new THREE.Object3D();
  private engines=[new THREE.Vector3(.66,-.25,-.3),new THREE.Vector3(-.66,-.25,-.3)];
  private last:(THREE.Vector3|null)[]=[null,null];
  constructor(scene:THREE.Scene,private max=120,size=.12,private life=750) {
    this.mesh=new THREE.InstancedMesh(new THREE.SphereGeometry(size,12,8),new THREE.MeshBasicMaterial({color:"#ffffff",transparent:true,opacity:.62,depthWrite:false}),max);
    this.mesh.count=0;
    this.mesh.frustumCulled=false;
    scene.add(this.mesh);
  }
  emit(plane:THREE.Object3D,now:number,velocity=new THREE.Vector3()) {
    plane.updateMatrixWorld();
    this.engines.forEach((engine,index)=>{
      const point=plane.localToWorld(engine.clone());
      const previous=this.last[index];
      // Fill the gap between frames so fast flight leaves a continuous trail, not dots.
      const steps=previous?Math.min(6,Math.max(1,Math.ceil(previous.distanceTo(point)/.09))):1;
      for(let i=1;i<=steps;i++) {
        this.puffs.push({p:previous?previous.clone().lerp(point,i/steps):point.clone(),v:velocity.clone(),born:now});
        if(this.puffs.length>this.max) this.puffs.shift();
      }
      this.last[index]=point;
    });
  }
  update(now:number,dt:number) {
    this.puffs=this.puffs.filter((puff)=>now-puff.born<this.life);
    this.puffs.forEach((puff,i)=>{
      const age=(now-puff.born)/this.life;
      puff.p.addScaledVector(puff.v,dt);
      this.dummy.position.copy(puff.p);
      this.dummy.scale.setScalar(Math.max(.001,(1-age)*(.55+1.6*age)));
      this.dummy.updateMatrix();
      this.mesh.setMatrixAt(i,this.dummy.matrix);
    });
    this.mesh.count=this.puffs.length;
    this.mesh.instanceMatrix.needsUpdate=true;
  }
}

/** Continuous, visibility-aware animation loop for small embedded scenes. */
function loop(canvas:HTMLCanvasElement,renderer:THREE.WebGLRenderer,scene:THREE.Scene,camera:THREE.PerspectiveCamera,reduced:boolean,step:(t:number,dt:number,now:number)=>void) {
  let raf=0, running=false, onscreen=true, last=performance.now();
  const start=last;
  const frame=(now:number)=>{
    const dt=THREE.MathUtils.clamp((now-last)/1000,0,.05);
    last=now;
    step((now-start)/1000,dt,now);
    renderer.render(scene,camera);
    if(running) raf=requestAnimationFrame(frame);
  };
  const update=()=>{
    const should=!reduced&&onscreen&&!document.hidden;
    if(should&&!running){running=true;last=performance.now();raf=requestAnimationFrame(frame);}
    else if(!should&&running){running=false;cancelAnimationFrame(raf);}
  };
  const visibility=new IntersectionObserver(([entry])=>{onscreen=entry.isIntersecting;update();});
  visibility.observe(canvas);
  const resize=new ResizeObserver(()=>{
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!w||!h) return;
    renderer.setSize(w,h,false);
    camera.aspect=w/h;
    camera.updateProjectionMatrix();
    if(!running) frame(performance.now());
  });
  resize.observe(canvas);
  document.addEventListener("visibilitychange",update);
  frame(performance.now());
  update();
  return ()=>{
    running=false;
    cancelAnimationFrame(raf);
    visibility.disconnect();
    resize.disconnect();
    document.removeEventListener("visibilitychange",update);
    disposeAll(scene,renderer);
  };
}

/** Hero: a plane gently cruising past drifting clouds. */
export function idlePlane(canvas:HTMLCanvasElement,reduced:boolean) {
  const w=canvas.clientWidth||240,h=canvas.clientHeight||170;
  const renderer=makeRenderer(canvas,w,h);
  const scene=new THREE.Scene();
  addLights(scene);
  const camera=new THREE.PerspectiveCamera(30,w/h,.1,50);
  camera.position.set(0,.4,8);
  camera.lookAt(0,0,0);
  const plane=buildPlane();
  plane.scale.setScalar(.82);
  scene.add(plane);
  const near=buildCloud(.96), far=buildCloud(.85);
  near.cloud.scale.setScalar(.5);
  far.cloud.scale.setScalar(.34);
  scene.add(near.cloud,far.cloud);
  const trail=new Contrail(scene,220,.06,900);
  const back=new THREE.Vector3();
  return loop(canvas,renderer,scene,camera,reduced,(t,dt,now)=>{
    plane.position.set(0,Math.sin(t*1.5)*.14,0);
    plane.rotation.set(.22+Math.sin(t*1.2)*.05,1.05+Math.sin(t*.6)*.08,Math.sin(t*1.1)*.14);
    back.set(0,0,-2.4).applyQuaternion(plane.quaternion);
    if(!reduced) trail.emit(plane,now,back);
    trail.update(now,dt);
    near.cloud.position.set(2.8-((t*.32+1.6)%5.6),-.95,-.6);
    far.cloud.position.set(2.8-((t*.18+4.2)%5.6),.95,-2.2);
  });
}

/** Loader: a plane circling a little low-poly world. */
export function orbitPlane(canvas:HTMLCanvasElement,reduced:boolean) {
  const w=canvas.clientWidth||200,h=canvas.clientHeight||200;
  const renderer=makeRenderer(canvas,w,h);
  const scene=new THREE.Scene();
  addLights(scene);
  const camera=new THREE.PerspectiveCamera(35,w/h,.1,50);
  camera.position.set(0,1.0,9.8);
  camera.lookAt(0,0,0);
  const globe=new THREE.Group();
  globe.add(new THREE.Mesh(new THREE.IcosahedronGeometry(1.2,3),new THREE.MeshStandardMaterial({color:COLORS.globe,flatShading:true,roughness:.9})));
  const landMaterial=new THREE.MeshStandardMaterial({color:COLORS.land,flatShading:true,roughness:.95});
  for(const [lat,lng,s] of [[.4,.3,.5],[-.3,1.9,.42],[.9,3.6,.36],[-.7,4.8,.46],[.1,5.6,.3]]) {
    const land=new THREE.Mesh(new THREE.IcosahedronGeometry(s,1),landMaterial);
    land.position.setFromSphericalCoords(1.02,Math.PI/2-lat,lng);
    land.scale.set(1,1,.35);
    land.lookAt(0,0,0);
    globe.add(land);
  }
  scene.add(globe);
  const orbit=new THREE.Group();
  orbit.rotation.set(.42,0,-.22);
  scene.add(orbit);
  const plane=buildPlane();
  plane.scale.setScalar(.34);
  orbit.add(plane);
  const ring=new THREE.Line(new THREE.BufferGeometry().setFromPoints(new THREE.EllipseCurve(0,0,2,2).getPoints(96).map((p)=>new THREE.Vector3(p.x,0,p.y))),new THREE.LineDashedMaterial({color:"#9fbb93",dashSize:.12,gapSize:.1,transparent:true,opacity:.7}));
  ring.computeLineDistances();
  orbit.add(ring);
  const trail=new Contrail(scene,260,.045,900);
  return loop(canvas,renderer,scene,camera,reduced,(t,dt,now)=>{
    const a=t*1.25+.8;
    globe.rotation.y=t*.25;
    plane.position.set(Math.cos(a)*2,Math.sin(t*2.4)*.06,Math.sin(a)*2);
    plane.rotation.set(0,-a,-.35);
    if(!reduced) trail.emit(plane,now);
    trail.update(now,dt);
  });
}

/** Full-screen takeoff: the plane leaves the clicked button, swoops toward you, and climbs away. */
export function flyPlane({canvas,origin,onOpen,onDone}:{canvas:HTMLCanvasElement;origin:{x:number;y:number};onOpen:()=>void;onDone:()=>void}) {
  const w=window.innerWidth,h=window.innerHeight;
  const renderer=makeRenderer(canvas,w,h);
  const scene=new THREE.Scene();
  addLights(scene);
  const distance=14;
  const camera=new THREE.PerspectiveCamera(35,w/h,.1,100);
  camera.position.set(0,0,distance);
  const visibleHeight=2*Math.tan(THREE.MathUtils.degToRad(17.5))*distance;
  const visibleWidth=visibleHeight*(w/h);
  const start=new THREE.Vector3((origin.x/w-.5)*visibleWidth,-(origin.y/h-.5)*visibleHeight,0);
  const curve=new THREE.CatmullRomCurve3([
    start,
    start.clone().lerp(new THREE.Vector3(0,0,0),.4).setZ(2.4),
    new THREE.Vector3(-visibleWidth*.04,visibleHeight*.04,5.6),
    new THREE.Vector3(visibleWidth*.3,visibleHeight*.3,1.4),
    new THREE.Vector3(visibleWidth*1.05,visibleHeight*1.05,-9),
  ],false,"catmullrom",.5);
  const plane=buildPlane();
  scene.add(plane);
  const trail=new Contrail(scene,420,.085,620);
  const clouds=[[-.44,-.36,-4,.6],[.44,-.4,-3,.5],[-.38,.38,-6,.7]].map(([x,y,z,s])=>{
    const item=buildCloud(.8);
    item.cloud.position.set(x*visibleWidth,y*visibleHeight,z);
    item.cloud.userData.base=item.cloud.position.x;
    item.cloud.userData.size=s;
    scene.add(item.cloud);
    return item;
  });
  const ease=(t:number)=>t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2;
  const duration=1900, began=performance.now();
  let raf=0, last=began, opened=false, finished=false, roll=0;
  const ahead=new THREE.Vector3(), tangent=new THREE.Vector3(), next=new THREE.Vector3();
  const finish=()=>{
    if(finished) return;
    finished=true;
    cancelAnimationFrame(raf);
    disposeAll(scene,renderer);
    onDone();
  };
  const frame=(now:number)=>{
    // rAF timestamps can precede `began`; clamp so the curve is never sampled outside [0, 1].
    const p=THREE.MathUtils.clamp((now-began)/duration,0,1), t=ease(p), dt=THREE.MathUtils.clamp((now-last)/1000,0,.05);
    last=now;
    plane.position.copy(curve.getPointAt(t));
    plane.lookAt(curve.getPointAt(Math.min(1,t+.012),ahead));
    curve.getTangentAt(t,tangent);
    curve.getTangentAt(Math.min(1,t+.05),next);
    const turn=tangent.x*next.y-tangent.y*next.x; // screen-space turning direction
    roll+=(THREE.MathUtils.clamp(turn*-14,-.95,.95)-roll)*.12;
    plane.rotateZ(roll);
    plane.scale.setScalar(THREE.MathUtils.lerp(.32,.9,Math.min(1,p/.2)));
    if(p<.94) trail.emit(plane,now);
    trail.update(now,dt);
    const presence=Math.sin(Math.PI*p);
    clouds.forEach(({cloud,material})=>{
      cloud.position.x=cloud.userData.base-p*1.6;
      cloud.scale.setScalar(Math.max(.001,presence*cloud.userData.size));
      material.opacity=.75*presence;
    });
    renderer.render(scene,camera);
    if(!opened&&p>=.6){opened=true;onOpen();}
    if(p>=1) finish(); else raf=requestAnimationFrame(frame);
  };
  raf=requestAnimationFrame(frame);
  return finish;
}
