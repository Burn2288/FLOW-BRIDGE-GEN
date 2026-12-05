# Read-only runtime identity, not infrastructure qualification.
python3 - <<'PYREMOTE'
import json,subprocess,datetime
rows=[]
for svc in ('bot','worker','miniapp'):
 d=json.loads(subprocess.check_output(['docker','inspect','flowbridge-vds-test-'+svc+'-1']))[0]
 image=json.loads(subprocess.check_output(['docker','image','inspect',d['Image']]))[0]
 labels=image.get('Config',{}).get('Labels',{}) or {}
 rows.append({'service':svc,'image':d['Image'],'head':labels.get('org.opencontainers.image.revision'),'tree':labels.get('com.flowbridge.source-tree'),'running':d['State']['Running']})
print(json.dumps({'classification':'READ_ONLY_RUNTIME_IDENTITY','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'services':rows}))
PYREMOTE
