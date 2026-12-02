cd /root/apps/releases/d808a29a73016dd926a8f45e0ecf274822fc3bd6
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml up -d --no-deps --no-build bot worker miniapp </dev/null
python3 - <<'PY'
import json,subprocess,pathlib
expected='sha256:6a317f7bda86f39d3033a8c6ad6b1413ef1f44fd9e32d2a9209ac894b11d3296'
for svc in ('bot','worker','miniapp'):
 d=json.loads(subprocess.check_output(['docker','inspect','flowbridge-vds-test-'+svc+'-1']))[0]
 assert d['Image']==expected and d['State']['Running']
 e=dict(x.split('=',1) for x in d['Config']['Env'])
 assert e['GENERATION_ENABLED']=='false' and e['PAYMENTS_ENABLED']=='false' and e['TOPUP_MODE']=='off'
 assert e['ACCESS_MODE']=='private' and int(e['Global_admin'])>0
 assert e['CATALOGUE_ENABLED']=='false' and e['ANYMODEL_TEST_ENABLED']=='false' and e['CLODEX_VIDEO_PILOT']=='false'
 assert not any(m['Destination'] in ('/app','/app/src','/app/miniapp') for m in d['Mounts'])
 print('RUNTIME',svc,'EXPECTED_IMAGE=True','PRIVATE_MODE=True','PAID_AND_PROVIDER_BACKGROUND_PATHS_DISABLED=True','RESTARTS='+str(d['RestartCount']))
PY
date -u +OBSERVED_AT=%FT%TZ
