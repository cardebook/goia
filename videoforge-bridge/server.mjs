import http from 'node:http';
import {randomBytes,timingSafeEqual} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const repo='cardebook/goia',branch='abl-videoforge-jobs-20261204',path='videoforge-cpu/request.json',first=47387397261;
const api='https://api.github.com/repos/'+repo;
const configured=()=>Boolean(process.env.GITHUB_JOB_TOKEN&&process.env.VIDEOFORGE_KEY&&process.env.VIDEOFORGE_KEY.length>=32);
const safeEqual=(a,b)=>{const x=Buffer.from(a||''),y=Buffer.from(b||'');return x.length===y.length&&timingSafeEqual(x,y)};
async function gh(route,{token,method='GET',body}={}){
 const res=await fetch(api+route,{method,signal:AbortSignal.timeout(15000),headers:{Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'AuBonLivre-VideoForge',...(token?{Authorization:'Bearer '+token}:{}),...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{})});
 if(!res.ok){const e=new Error('GitHub API status '+res.status);e.status=res.status;throw e;}return res.json();
}
const pick=x=>({id:x.id,status:x.status,conclusion:x.conclusion,head_sha:x.head_sha,created_at:x.created_at,url:x.html_url});
let cache=null,expires=0,submitting=false;
async function jobs(fresh=false){
 if(!fresh&&cache&&Date.now()<expires)return cache;
 const [test,list]=await Promise.all([gh('/actions/runs/'+first),gh('/actions/runs?branch='+branch+'&per_page=10')]);
 cache={test:pick(test),jobs:list.workflow_runs.filter(x=>x.name==='VideoForge queued CPU job').map(pick)};
 expires=Date.now()+20000;return cache;
}
export function createServer(){
 return http.createServer(async(req,res)=>{
  const reply=(status,data)=>{res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(JSON.stringify(data));};
  try{
   const url=new URL(req.url,'http://localhost');
   if(req.method==='GET'&&(url.pathname==='/'||url.pathname==='/health'))return reply(200,{service:'Au Bon Livre VideoForge Bridge',version:'0.1.0',device:'GitHub Actions CPU',submission_enabled:configured(),public_prompts_only:true,api:['GET /jobs','GET /jobs/:runId','POST /jobs (authenticated)'],cache:'GitHub Actions, verified weights; subject to eviction'});
   if(req.method==='GET'&&url.pathname==='/jobs')return reply(200,await jobs());
   const match=url.pathname.match(/^\/jobs\/([0-9]{1,15})$/);
   if(req.method==='GET'&&match){
    const run=await gh('/actions/runs/'+match[1]);
    if(run.id!==first&&(run.head_branch!==branch||run.name!=='VideoForge queued CPU job'))return reply(404,{error:'Unknown VideoForge job'});
    const artifacts=await gh('/actions/runs/'+match[1]+'/artifacts');
    return reply(200,{...pick(run),artifacts:artifacts.artifacts.map(a=>({id:a.id,name:a.name,expired:a.expired,url:'https://github.com/'+repo+'/actions/runs/'+run.id+'/artifacts/'+a.id}))});
   }
   if(req.method!=='POST'||url.pathname!=='/jobs')return reply(404,{error:'Not found'});
   if(!configured())return reply(503,{error:'Submission disabled; owner must configure credentials in Render'});
   if(!safeEqual(req.headers.authorization,'Bearer '+process.env.VIDEOFORGE_KEY))return reply(401,{error:'Unauthorized'});
   if(submitting)return reply(409,{error:'Submission already in progress'});
   submitting=true;
   try{
    let size=0,chunks=[];for await(const chunk of req){size+=chunk.length;if(size>4096)return reply(413,{error:'Request too large'});chunks.push(chunk);}
    let data;try{data=JSON.parse(Buffer.concat(chunks).toString('utf8'));}catch{return reply(400,{error:'Invalid JSON'});}
    if(!data||typeof data.prompt!=='string'||data.prompt.trim().length<1||data.prompt.length>500||/[\x00-\x1f]/u.test(data.prompt)||data.public!==true)return reply(400,{error:'Public non-confidential prompt required (1-500 characters, public:true)'});
    const seed=data.seed??42;if(!Number.isSafeInteger(seed)||seed<0||seed>2147483647)return reply(400,{error:'Invalid seed'});
    const state=await jobs(true);
    if([state.test,...state.jobs].some(x=>x.status!=='completed'))return reply(409,{error:'A VideoForge run is active'});
    const latest=state.jobs[0];if(latest&&Date.now()-Date.parse(latest.created_at)<120000)return reply(429,{error:'Job cooldown'});
    const token=process.env.GITHUB_JOB_TOKEN;
    let sha;try{sha=(await gh('/contents/'+path+'?ref='+branch,{token})).sha;}catch(e){if(e.status!==404)throw e;}
    const id=randomBytes(16).toString('hex');
    const body={message:'VideoForge public job '+id,content:Buffer.from(JSON.stringify({id,prompt:data.prompt.trim(),seed})+'\n').toString('base64'),branch,...(sha?{sha}:{})};
    const result=await gh('/contents/'+path,{method:'PUT',token,body});
    expires=0;return reply(202,{id,commit:result.commit.sha,status:'submitted',runs_url:'https://github.com/'+repo+'/actions?query=branch%3A'+branch});
   }finally{submitting=false;}
  }catch(e){return reply(502,{error:'Upstream unavailable',status:e.status||null});}
 });
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)createServer().listen(Number(process.env.PORT||10000),'0.0.0.0',()=>console.log('VideoForge bridge ready; authenticated submission '+(configured()?'enabled':'disabled')));
