backup=/root/flowbridge-qualification/20261202-c049
mkdir -p "$backup/restored-media"
tar -xzf "$backup/media.tar.gz" -C "$backup/restored-media"
python3 - <<'PY'
import pathlib,hashlib,json,subprocess
b=pathlib.Path('/root/flowbridge-qualification/20261202-c049/restored-media')
def hashes(root):return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}
for v in ('audio','catalogue'):
 name='flowbridge-vds-test_'+v
 before=hashes(pathlib.Path('/var/lib/docker/volumes')/name/'_data')
 restored=hashes(b/name/'_data')
 assert before==restored
 print('MEDIA_RESTORE_SHA256_MATCH',v,len(before))
for svc in ('bot','worker','miniapp','db'):
 d=json.loads(subprocess.check_output(['docker','inspect','flowbridge-vds-test-'+svc+'-1']))[0]
 print('CONTAINER',svc,'state='+d['State']['Status'],'restarts='+str(d['RestartCount']))
 if svc=='miniapp':
  e=dict(x.split('=',1) for x in d['Config']['Env'])
  assert e['GENERATION_ENABLED']=='false' and e['PAYMENTS_ENABLED']=='false'
  assert e['TOPUP_MODE']=='off' and e['CLODEX_MUSIC_LIVE']=='false' and e['FAL_MUSIC_LIVE']=='false'
  assert not e.get('DISPOSABLE_POSTGRES_PROFILE')
  print('PAID_PATHS_DISABLED=PASS; DISPOSABLE_PROFILE_ABSENT=PASS')
  logs=subprocess.run(['docker','logs','--tail','300',d['Id']],capture_output=True,text=True)
  text=logs.stdout+logs.stderr
  print('RECENT_BACKEND_TRACEBACK_COUNT='+str(text.count('Traceback (most recent call last)')))
PY
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/source-after-anonymous-http.txt" 2>&1
python3 - <<'PY'
import json,pathlib
p=pathlib.Path('/root/flowbridge-qualification/20261202-c049')
def rows(n):return {r['table']:r for x in (p/n).read_text().splitlines() if 'NOTICE:  ROWSET ' in x for r in [json.loads(x.split('NOTICE:  ROWSET ',1)[1])]}
assert rows('source-after-upgrade.txt')==rows('source-after-anonymous-http.txt')
print('ALL_TABLES_UNCHANGED_AFTER_ANONYMOUS_HTTP=PASS')
PY
date -u +OBSERVED_AT=%FT%TZ
ss -ltn | awk 'NR==1 || /:22 |:80 |:443 |:8091 |:5432 /'
