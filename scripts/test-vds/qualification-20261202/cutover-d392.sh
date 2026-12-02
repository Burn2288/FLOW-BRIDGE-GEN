umask 077
release=/root/apps/releases/d392088e62dd5225c26ef1e40093acca4a069c45
backup=/root/flowbridge-qualification/20261202-pre-d392-cutover
[[ ! -e $backup ]] || { echo CUTOVER_BACKUP_ALREADY_EXISTS; exit 79; }
mkdir -m 700 "$backup"
cd /root/apps/releases/d808a29a73016dd926a8f45e0ecf274822fc3bd6
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml stop bot worker miniapp </dev/null
active=$(docker exec -u postgres flowbridge-vds-test-db-1 psql -X -U elevenbot -d elevenbot -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'")
[[ $active == 0 ]] || { echo UNEXPECTED_DB_CONNECTIONS; exit 80; }
cp -p .env compose.qualification.yaml "$backup/"
docker exec -u postgres flowbridge-vds-test-db-1 pg_dump -U elevenbot -d elevenbot -Fc > "$backup/database.dump"
test -s "$backup/database.dump"
sha256sum "$backup/database.dump" > "$backup/SHA256SUMS"
sha256sum -c "$backup/SHA256SUMS"
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/before.txt" 2>&1
cd "$release"
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml run --rm --no-deps -T -v /root/flowbridge-qualify-migration.py:/run/qualify.py:ro --entrypoint python migrate /run/qualify.py elevenbot </dev/null
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/after.txt" 2>&1
python3 - <<'PY'
import json,pathlib
p=pathlib.Path('/root/flowbridge-qualification/20261202-pre-d392-cutover')
def rows(n):return {r['table']:r for x in (p/n).read_text().splitlines() if 'NOTICE:  ROWSET ' in x for r in [json.loads(x.split('NOTICE:  ROWSET ',1)[1])]}
assert rows('before.txt')==rows('after.txt')
print('IDEMPOTENT_MIGRATION_ACL_ALL_TABLES_PRESERVED=PASS')
PY
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml up -d --no-deps --no-build bot worker miniapp </dev/null
python3 - <<'PY'
import json,subprocess,pathlib
p=pathlib.Path('.'); expected=json.loads((p/'source-hashes.json').read_text())
image='sha256:44f518cf543e02ac1847bf304a126d84317f289fb0e3d469acdf893fb27886f3'
code='import pathlib,hashlib,elevenbot,miniapp\nexpected='+repr(expected)+'\n'
code+='\nfor name,digest in expected.items():\n assert hashlib.sha256((pathlib.Path("/app")/name).read_bytes()).hexdigest()==digest,name\n'
code+='assert elevenbot.__file__.startswith("/app/src/")\nassert miniapp.__file__.startswith("/app/miniapp/")\nprint("SOURCE_HASHES=PASS; FILES="+str(len(expected)))\n'
for svc in ('bot','worker','miniapp'):
 name='flowbridge-vds-test-'+svc+'-1'
 d=json.loads(subprocess.check_output(['docker','inspect',name]))[0]
 assert d['Image']==image and d['State']['Running'] and d['RestartCount']==0
 assert not any(m['Destination'] in ('/app','/app/src','/app/miniapp') for m in d['Mounts'])
 subprocess.run(['docker','exec','-i',name,'python','-'],input=code.encode(),check=True)
 print('ATTESTED_SERVICE',svc,'EXPECTED_IMAGE=True','CODE_BIND_MOUNTS=False')
print('DEPLOYED_HEAD=d392088e62dd5225c26ef1e40093acca4a069c45; DEPLOYED_TREE=2abb129eaa4a29a9bd2a520e729e81bf256040b1')
PY
date -u +OBSERVED_AT=%FT%TZ
