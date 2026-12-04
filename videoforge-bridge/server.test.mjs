import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from './server.mjs';
test('health and safe disabled submission',async()=>{
 delete process.env.GITHUB_JOB_TOKEN;delete process.env.VIDEOFORGE_KEY;
 const server=createServer();await new Promise(r=>server.listen(0,'127.0.0.1',r));
 try{
 const base='http://127.0.0.1:'+server.address().port;
 const h=await fetch(base+'/health');assert.equal(h.status,200);assert.equal((await h.json()).submission_enabled,false);
 assert.equal((await fetch(base+'/jobs',{method:'POST',body:'{}'})).status,503);
 assert.equal((await fetch(base+'/missing')).status,404);
 }finally{server.close();}
});
