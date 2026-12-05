import {clamp} from "./core.mjs";
// A deliberately stylized 2.5D face rig. Independent eyes, brows, jaw, lip contours,
// gaze, cheeks and head-pose projection. No 3D reconstruction of the user.
export function drawAvatar(canvas,s={},p={},overlay=false){
 const c=canvas.getContext("2d"),W=canvas.width,H=canvas.height;const v=k=>clamp(s[k]||0);
 const yaw=clamp(p.yaw||0,-.9,.9),pitch=clamp(p.pitch||0,-.8,.8),roll=p.roll||0;
 c.clearRect(0,0,W,H);const bg=c.createRadialGradient(W*.5,H*.38,25,W*.5,H*.4,W*.7);bg.addColorStop(0,"#514875");bg.addColorStop(1,"#201e34");c.fillStyle=bg;c.fillRect(0,0,W,H);
 c.strokeStyle="#b9a2ff12";c.lineWidth=1;for(let i=0;i<8;i++){c.beginPath();c.arc(W*.5,H*.44,100+i*44,0,Math.PI*2);c.stroke()}
 c.save();c.translate(W/2+(p.tx||0)*35,H*.53+(p.ty||0)*35);c.scale(H/720,H/720);
 function path(fn,fill,stroke,width=3){c.beginPath();fn(c);if(fill){c.fillStyle=fill;c.fill()}if(stroke){c.lineWidth=width;c.strokeStyle=stroke;c.lineCap="round";c.lineJoin="round";c.stroke()}}
 function ell(x,y,rx,ry,fill,stroke=null){path(q=>q.ellipse(x,y,Math.max(.2,rx),Math.max(.2,ry),0,0,Math.PI*2),fill,stroke)}
 function grad(x0,y0,x1,y1,a,b){const g=c.createLinearGradient(x0,y0,x1,y1);g.addColorStop(0,a);g.addColorStop(1,b);return g}
 // Shoulders remain stable, with the head's independent movement.
 path(q=>{q.moveTo(-265,340);q.quadraticCurveTo(-250,225,-142,191);q.lineTo(-69,169);q.lineTo(69,169);q.lineTo(142,191);q.quadraticCurveTo(250,225,265,340);q.closePath()},grad(-170,160,180,340,"#547b96","#26344f"),"#26344d",4);
 path(q=>{q.moveTo(-62,103);q.lineTo(-59,185);q.quadraticCurveTo(0,231,59,185);q.lineTo(62,103);q.closePath()},grad(-55,110,60,205,"#d39477","#a76558"),"#85524a",3);
 path(q=>{q.moveTo(-94,181);q.quadraticCurveTo(0,254,94,181)},null,"#9bb2bf",12);
 c.save();c.translate(yaw*26,-24+pitch*24);c.rotate(roll);
 const jaw=v("jawOpen"),puff=v("cheekPuff"),noseX=yaw*62,sy=pitch*25,jawX=(v("jawLeft")-v("jawRight"))*15;
 const skin=grad(-130,-170,130,165,"#ffe1b9","#c37b65");
 for(const side of [-1,1]){const xx=side*148+yaw*20;ell(xx,-16+sy,28*(1+side*yaw*.2),46,skin,"#995c55");ell(xx,-16+sy,12,25,"#b97465")}
 path(q=>{q.moveTo(-146,-104);q.bezierCurveTo(-145,-240,140,-239,147,-104);q.bezierCurveTo(163+puff*10,-15,137+puff*8,85,80+jawX,136+jaw*27);q.quadraticCurveTo(jawX,176+jaw*33,-80+jawX,136+jaw*27);q.bezierCurveTo(-137-puff*8,85,-163-puff*10,-15,-146,-104);q.closePath()},skin,"#82524b",3.3);
 // Soft cheek color, only when visible.
 for(const side of [-1,1]){const gx=side*94+noseX*.48,gy=50+sy;const g=c.createRadialGradient(gx,gy,2,gx,gy,42);g.addColorStop(0,"rgba(213,101,108,"+(.20+.20*v(side<0?"cheekSquintLeft":"cheekSquintRight"))+")");g.addColorStop(1,"rgba(213,101,108,0)");ell(gx,gy,48,31,g)}
 // Hair with several distinct sculpted locks.
 const hair=grad(-130,-200,130,-50,"#3b2b45","#151b2d");
 path(q=>{q.moveTo(-145,-32);q.bezierCurveTo(-188,-121,-146,-207,-86,-224);q.bezierCurveTo(-36,-252,22,-235,49,-244);q.bezierCurveTo(95,-265,150,-219,159,-160);q.bezierCurveTo(180,-112,159,-61,148,-35);q.quadraticCurveTo(119,-88,116,-135);q.bezierCurveTo(51,-109,25,-171,-11,-154);q.bezierCurveTo(-47,-109,-101,-113,-125,-88);q.lineTo(-145,-32);q.closePath()},hair,"#161a29",3);
 for(let i=0;i<5;i++)path(q=>{q.moveTo(-115+i*35,-178-i%2*13);q.quadraticCurveTo(-69+i*32,-225,3+i*27,-175)},null,"#8a6c9058",3.5);
 const eyes=[];
 for(const side of [-1,1]){
  // Anatomical side mapping supplied by the app; screen left/right here.
  const key=side<0?"Left":"Right",xx=side*66+noseX*.6,yy=-40+sy;const shrink=1+side*yaw*.25;
  const blink=v("eyeBlink"+key),squint=v("eyeSquint"+key),wide=v("eyeWide"+key);
  const height=Math.max(1.5,23*(1-blink*.96-squint*.24+wide*.35));const width=40*shrink;
  const raise=20*v("browOuterUp"+key)+13*v("browInnerUp")-17*v("browDown"+key);
  const by=yy-45-raise;
  path(q=>{q.moveTo(xx-width*.85,by+5);q.quadraticCurveTo(xx-7,by-9-5*v("browInnerUp"),xx+width*.8,by+3)},null,"#493243",9);
  c.save();c.beginPath();c.moveTo(xx-width,yy);c.bezierCurveTo(xx-width*.5,yy-height*1.35,xx+width*.5,yy-height*1.35,xx+width,yy);c.bezierCurveTo(xx+width*.6,yy+height,xx-width*.6,yy+height,xx-width,yy);c.clip();c.fillStyle="#fff6e8";c.fillRect(xx-width,yy-height*2,width*2,height*4);
  const gazeX=(v("eyeLookOut"+key)-v("eyeLookIn"+key))*side*15+yaw*8,gazeY=(v("eyeLookDown"+key)-v("eyeLookUp"+key))*13;
  ell(xx+gazeX,yy+gazeY,16*shrink,20,"#527e83");ell(xx+gazeX,yy+gazeY,8*shrink,12,"#172b39");ell(xx+gazeX-4,yy+gazeY-5,4,5,"#fff");c.restore();
  path(q=>{q.moveTo(xx-width,yy);q.bezierCurveTo(xx-width*.5,yy-height*1.35,xx+width*.5,yy-height*1.35,xx+width,yy);q.bezierCurveTo(xx+width*.6,yy+height,xx-width*.6,yy+height,xx-width,yy)},null,"#50374a",3.5);
  eyes.push([xx,yy]);}
 // Nose follows head turn and facial sneer.
 const nx=noseX,ny=6+sy;path(q=>{q.moveTo(nx-10,ny-34);q.quadraticCurveTo(nx+14,ny-2,nx+15,ny+8);q.quadraticCurveTo(nx+6,ny+18,nx-12,ny+11)},null,"#a26962",4);
 ell(nx-11,ny+12,6,3,"#a0625a");ell(nx+11,ny+12,6,3,"#a0625a");
 const smileL=v("mouthSmileLeft"),smileR=v("mouthSmileRight"),frownL=v("mouthFrownLeft"),frownR=v("mouthFrownRight");
 const pucker=Math.max(v("mouthPucker"),v("mouthFunnel")*.82),stretch=(v("mouthStretchLeft")+v("mouthStretchRight"))*.5;
 const mx=jawX+noseX*.6+(v("mouthLeft")-v("mouthRight"))*10,my=83+sy+jaw*8;
 const mw=clamp(49+16*(smileL+smileR)+14*stretch-32*pucker,15,85);
 const open=clamp(Math.max(jaw*.95,v("mouthFunnel")*.68,(v("mouthLowerDownLeft")+v("mouthLowerDownRight"))*.35)-v("mouthClose")*.5);
 const mh=2.5+open*35+8*pucker;
 const ly=my-18*smileL+12*frownL,ry=my-18*smileR+12*frownR;
 const top=my-mh*.65-7*(v("mouthUpperUpLeft")+v("mouthUpperUpRight"))/2,bottom=my+mh*1.08+6*jaw;
 path(q=>{q.moveTo(mx-mw,ly);q.quadraticCurveTo(mx-22,top-5,mx,top);q.quadraticCurveTo(mx+22,top-5,mx+mw,ry);q.quadraticCurveTo(mx+mw*.45,bottom,mx,bottom);q.quadraticCurveTo(mx-mw*.45,bottom,mx-mw,ly);q.closePath()},"#713b48","#9d4c55",4);
 if(open>.075||smileL+smileR>.55){
  c.save();c.beginPath();c.moveTo(mx-mw,ly);c.quadraticCurveTo(mx-22,top-5,mx,top);c.quadraticCurveTo(mx+22,top-5,mx+mw,ry);c.quadraticCurveTo(mx+mw*.45,bottom,mx,bottom);c.quadraticCurveTo(mx-mw*.45,bottom,mx-mw,ly);c.clip();
  path(q=>{q.moveTo(mx-mw,top-6);q.lineTo(mx+mw,top-6);q.lineTo(mx+mw,top+mh*.54);q.quadraticCurveTo(mx,my-3,mx-mw,top+mh*.54);q.closePath()},"#fff0dd");
  ell(mx,bottom-5,mw*.48,Math.min(11,mh*.5),"#d98490");c.restore();
 }
 path(q=>{q.moveTo(mx-mw*.55,bottom+12);q.quadraticCurveTo(mx,bottom+21,mx+mw*.55,bottom+12)},null,"#ba8074",2.5);
 if(overlay){c.fillStyle="#7df4d4";for(const [x,y] of [...eyes,[nx,ny],[mx-mw,ly],[mx+mw,ry],[mx,top],[mx,bottom],[0,-190],[jawX,150+jaw*30]]){c.beginPath();c.arc(x,y,4,0,2*Math.PI);c.fill()}c.strokeStyle="#7df4d488";c.setLineDash([5,6]);c.beginPath();c.moveTo(0,-195);c.lineTo(nx,ny);c.lineTo(mx,my);c.lineTo(jawX,150+jaw*30);c.stroke();c.setLineDash([])}
 c.restore();c.restore();
}
