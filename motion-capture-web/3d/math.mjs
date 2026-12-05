// Browser port of ABL QualityForge capture conventions: observed points remain absent when lost.
export const clamp=(v,a=0,b=1)=>Math.max(a,Math.min(b,v));
export const visible=(p,i,min=.48)=>!!p?.[i]&&Number.isFinite(p[i].x)&&Number.isFinite(p[i].y)&&Number.isFinite(p[i].z??0)&&(p[i].visibility??1)>=min&&(p[i].presence??1)>=min;
export function associateHands(hand,pose){
 const out={};const p=pose||[];
 const obs=hand?.landmarks||[],world=hand?.worldLandmarks||[];
 const candidates=obs.map((points,i)=>({points,world:world[i]||null,label:hand?.handedness?.[i]?.[0]?.categoryName||hand?.handednesses?.[i]?.[0]?.categoryName,confidence:hand?.handedness?.[i]?.[0]?.score??hand?.handednesses?.[i]?.[0]?.score??0}));
 // Nearest observed anatomical pose wrist, one-to-one, not mirror-dependent handedness guesses.
 const pairs=[];for(let i=0;i<candidates.length;i++)for(const [side,index] of [["left",15],["right",16]])if(visible(p,index)&&candidates[i].points?.[0]){const a=p[index],b=candidates[i].points[0];pairs.push({i,side,d:Math.hypot(a.x-b.x,a.y-b.y)})}
 pairs.sort((a,b)=>a.d-b.d);const used=new Set();
 for(const x of pairs){if(x.d>.20||used.has(x.i)||out[x.side])continue;out[x.side]=candidates[x.i];used.add(x.i)}
 // When wrists are hidden, handedness alone is not sufficient to attach an arm.
 return out
}
export function packFrame(time,face,pose,hands){
 const p=pose?.landmarks?.[0],w=pose?.worldLandmarks?.[0],f=face?.faceBlendshapes?.[0]?.categories;
 const coords=a=>a?.map(q=>({x:q.x,y:q.y,z:q.z,visibility:q.visibility??null,presence:q.presence??null}))||null;
 return {t:time,face:f?Object.fromEntries(f.filter(x=>Number.isFinite(x.score)).map(x=>[x.categoryName,x.score])):null,headMatrix:face?.facialTransformationMatrixes?.[0]?.data?Array.from(face.facialTransformationMatrixes[0].data):null,pose:coords(p),poseWorld:coords(w),hands:Object.entries(hands||{}).map(([side,h])=>({side,normalized:coords(h.points),world:coords(h.world)}))}
}
