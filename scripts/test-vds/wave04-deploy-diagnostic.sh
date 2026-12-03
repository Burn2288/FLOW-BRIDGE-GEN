python3 - <<'PYREMOTE'
import json,subprocess,pathlib
head=json.load(open('/root/flowbridge-wave04-manifest.json'))['source_head']
p=pathlib.Path('/root/apps/releases')/head
cfg=json.loads(subprocess.check_output(['docker','compose','-p','flowbridge-vds-test','-f','compose.yaml','-f','compose.miniapp.yaml','-f','compose.qualification.yaml','config','--format','json'],cwd=p))
image=subprocess.check_output(['docker','image','inspect','flowbridge-vds-test:'+head[:12],'--format','{{.Id}}'],text=True).strip()
print(json.dumps({'expected_image':image,'compose_images':{k:cfg['services'][k]['image'] for k in ('bot','worker','miniapp')}}))
for svc in ('bot','worker','miniapp'):
 d=json.loads(subprocess.check_output(['docker','inspect','flowbridge-vds-test-'+svc+'-1']))[0]
 print(json.dumps({'current_service':svc,'image':d['Image'],'running':d['State']['Running'],'restarts':d['RestartCount'],'exit':d['State']['ExitCode']}))
raw=subprocess.check_output(['docker','events','--since','20m','--until','1s','--filter','label=com.docker.compose.project=flowbridge-vds-test','--filter','event=die','--format','{{json .}}'],text=True)
for line in raw.splitlines():
 e=json.loads(line);a=e.get('Actor',{}).get('Attributes',{});print(json.dumps({'event':'die','service':a.get('com.docker.compose.service'),'image':a.get('image'),'exit':a.get('exitCode')}))
PYREMOTE
