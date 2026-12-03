umask 077
head=$(python3 -c "import json;print(json.load(open('/root/flowbridge-native-manifest.json'))['source_head'])")
[[ $head =~ ^[0-9a-f]{40}$ ]] || exit 78
release=/root/apps/releases/$head
backup=/root/flowbridge-qualification/native-pre-${head:0:12}
[[ ! -e $backup ]] || exit 79
mkdir -m 700 "$backup"
active_release=$(docker inspect flowbridge-vds-test-bot-1 --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
[[ $active_release =~ ^/root/apps/releases/[0-9a-f]{40}$ && $active_release != "$release" ]] || exit 78
cd "$active_release"
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml stop bot worker miniapp </dev/null
active=$(docker exec -u postgres flowbridge-vds-test-db-1 psql -X -U elevenbot -d elevenbot -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'")
[[ $active == 0 ]] || exit 80
cp -p .env compose.qualification.yaml "$backup/"
docker exec -u postgres flowbridge-vds-test-db-1 pg_dump -U elevenbot -d elevenbot -Fc > "$backup/database.dump"
test -s "$backup/database.dump"
sha256sum "$backup/database.dump" > "$backup/SHA256SUMS"
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/before.txt" 2>&1
cd "$release"
# No schema changes in this candidate; repeat the existing migration/ACL gate.
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml run --rm --no-deps -T -v /root/flowbridge-qualify-migration.py:/run/qualify.py:ro --entrypoint python migrate /run/qualify.py elevenbot </dev/null
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/after.txt" 2>&1
python3 - "$backup" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1])
def rows(n):return {r['table']:r for x in (p/n).read_text().splitlines() if 'NOTICE:  ROWSET ' in x for r in [json.loads(x.split('NOTICE:  ROWSET ',1)[1])]}
assert rows('before.txt')==rows('after.txt')
print('PRESERVED_TABLES='+str(len(rows('before.txt'))))
PY
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml up -d --no-deps --no-build bot worker miniapp </dev/null
python3 - <<'PY'
import json,subprocess,pathlib
p=pathlib.Path('.'); expected=json.loads((p/'source-hashes.json').read_text());m=json.loads((p/'release-manifest.json').read_text())
image=subprocess.check_output(['docker','image','inspect','flowbridge-vds-test:'+m['source_head'][:12],'--format','{{.Id}}'],text=True).strip()
code='import pathlib,hashlib\nexpected='+repr(expected)+'\n'
code+='\nfor name,digest in expected.items():\n assert hashlib.sha256((pathlib.Path("/app")/name).read_bytes()).hexdigest()==digest,name\n'
code+='print("SOURCE_HASHES=PASS; FILES="+str(len(expected)))\n'
for svc in ('bot','worker','miniapp'):
 name='flowbridge-vds-test-'+svc+'-1';d=json.loads(subprocess.check_output(['docker','inspect',name]))[0]
 assert d['Image']==image and d['State']['Running'] and d['RestartCount']==0
 assert not any(x['Destination'] in ('/app','/app/src','/app/miniapp') for x in d['Mounts'])
 subprocess.run(['docker','exec','-i',name,'python','-'],input=code.encode(),check=True)
 print('ATTESTED_SERVICE='+svc)
print('DEPLOYED_HEAD='+m['source_head']+'; DEPLOYED_TREE='+m['source_tree']+'; IMAGE='+image)
PY
date -u +OBSERVED_AT=%FT%TZ
