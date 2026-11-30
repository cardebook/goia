#!/usr/bin/env python3
"""Local authenticated job API for a future interface. Single worker, no arbitrary commands."""
import argparse, concurrent.futures, hmac, json, os, re, secrets, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from autonomous import load,save
HERE=Path(__file__).resolve().parent
class Jobs:
    def __init__(self,root,config):
        self.root=root.resolve();self.root.mkdir(parents=True,exist_ok=True);self.config=config.resolve();self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=1);self.lock=threading.Lock();self.pending=0
    def submit(self,request):
        if isinstance(request,dict):
            from forge3d import validate_task
            validate_task(request)
        elif not isinstance(request,str) or not 1<=len(request.strip())<=2000:raise ValueError('Request must contain 1–2000 characters')
        with self.lock:
            if self.pending>=8:raise OverflowError('Queue full')
            id=secrets.token_hex(16);folder=self.root/id;folder.mkdir();save(folder/'job.json',{'id':id,'state':'QUEUED','request':request});self.pending+=1
            self.pool.submit(self.run,id,request)
        return id
    def run(self,id,request):
        folder=self.root/id
        try:
            save(folder/'job.json',{'id':id,'state':'RUNNING','request':request})
            if isinstance(request,dict):
                save(folder/'task.json',request)
                cmd=[sys.executable,str(HERE/'forge3d.py'),'--task',str(folder/'task.json'),'--config',str(self.config),'--output',str(folder/'project')]
            else:cmd=[sys.executable,str(HERE/'music_director.py'),request,'--config',str(self.config),'--output',str(folder/'project'),'--accept-model-licenses']
            with (folder/'worker.log').open('wb') as f:r=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=7200)
            status=load(folder/'project/status.json');save(folder/'job.json',{'id':id,'state':status['state'] if r.returncode==0 else 'BLOCKED','exit_code':r.returncode,'request':request})
        except Exception as e:save(folder/'job.json',{'id':id,'state':'BLOCKED','error':str(e)})
        finally:
            with self.lock:self.pending-=1
    def get(self,id):
        if not re.fullmatch('[0-9a-f]{32}',id):raise ValueError('Invalid ID')
        f=self.root/id;job=load(f/'job.json');p=f/'project/status.json'
        if p.is_file():
            status=load(p);job['project_state']=status['state'];job['stage']=status.get('stage');job['error']=status.get('error');job['result']=status.get('result') if job['state']=='COMPLETED' else None
        return job

def serve(root,config,port,token):
    jobs=Jobs(root,config)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def reply(self,code,body):
            b=json.dumps(body,ensure_ascii=False).encode();self.send_response(code);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b)
        def auth(self):
            if not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+token):self.reply(401,{'error':'Unauthorized'});return False
            return True
        def do_POST(self):
            if not self.auth():return
            if self.path!='/v1/jobs':return self.reply(404,{'error':'Not found'})
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 1<=n<=10000:raise ValueError('Invalid body length')
                data=json.loads(self.rfile.read(n));
                if set(data)=={'request'}:request=data['request']
                elif set(data)=={'task'}:request=data['task']
                else:raise ValueError('Expected one request or task')
                self.reply(202,{'id':jobs.submit(request),'state':'QUEUED'})
            except OverflowError as e:self.reply(429,{'error':str(e)})
            except (ValueError,TypeError,KeyError):self.reply(400,{'error':'Invalid request'})
        def do_GET(self):
            if not self.auth():return
            if self.path=='/v1/health':return self.reply(200,{'status':'ok','pending':jobs.pending})
            m=re.fullmatch('/v1/jobs/([0-9a-f]{32})(?:/(result)|/artifacts/([a-z0-9_]+))?',self.path)
            if not m:return self.reply(404,{'error':'Not found'})
            try:
                job=jobs.get(m[1]);
                if not m[2] and not m[3]:return self.reply(200,job)
                if job['state']!='COMPLETED' or not job.get('result'):return self.reply(409,{'error':'No validated output'})
                root=(jobs.root/m[1]/'project').resolve()
                status=load(root/'status.json')
                artifact=status.get('artifacts',{}).get(m[3]) if m[3] else job['result']
                if not isinstance(artifact,dict):raise ValueError('Unavailable artifact')
                p=(root/artifact['path']).resolve()
                from autonomous import sha
                if not p.is_relative_to(root) or sha(p)!=artifact['sha256']:raise ValueError('Result integrity failed')
                self.send_response(200);self.send_header('Content-Type',{'.mp4':'video/mp4','.wav':'audio/wav','.png':'image/png','.glb':'model/gltf-binary','.json':'application/json'}.get(p.suffix,'application/octet-stream'));self.send_header('Content-Length',str(p.stat().st_size));self.send_header('Cache-Control','no-store');self.end_headers()
                with p.open('rb') as f:
                    while b:=f.read(1024*1024):self.wfile.write(b)
            except (FileNotFoundError,ValueError,KeyError):self.reply(404,{'error':'Unavailable'})
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.serve_forever()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--jobs',type=Path,required=True);p.add_argument('--port',type=int,default=8090);p.add_argument('--accept-model-licenses',action='store_true');a=p.parse_args();token=os.environ.get('ABL_DIRECTOR_TOKEN','')
    if not a.accept_model_licenses or len(token)<24:p.error('Model license acceptance and ABL_DIRECTOR_TOKEN (24+ chars) required')
    serve(a.jobs,a.config,a.port,token)

