set -Eeuo pipefail
umask 077
head=$(python3 -c "import json;print(json.load(open('/root/flowbridge-wave04-manifest.json'))['source_head'])")
[[ $head =~ ^[0-9a-f]{40}$ ]] || exit 78
release=/root/apps/releases/$head
active_release=$(docker inspect flowbridge-vds-test-bot-1 --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
[[ $active_release =~ ^/root/apps/releases/[0-9a-f]{40}$ && $active_release != "$release" ]] || exit 78
backup=/root/flowbridge-qualification/r108-pre-${head:0:12}-$(date -u +%Y%m%dT%H%M%SZ)
[[ ! -e $backup ]] || exit 79
free=$(df --output=avail -B1 /root/apps/releases | tail -1)
db_size=$(docker exec -u postgres flowbridge-vds-test-db-1 psql -X -At -U elevenbot -d elevenbot -c 'SELECT pg_database_size(current_database())')
(( free >= db_size * 2 + 536870912 )) || { echo BACKUP_SPACE_INSUFFICIENT; exit 78; }
mkdir -m 700 "$backup"
cmp "$active_release/.env" "$release/.env"
cd "$active_release"
# Stop writers only for backup and exact before/after preservation comparison.
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml stop bot worker miniapp </dev/null
rollback() { cd "$active_release"; docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml up -d --no-deps --no-build bot worker miniapp </dev/null; }
trap rollback ERR
docker exec -u postgres flowbridge-vds-test-db-1 pg_dump -U elevenbot -d elevenbot -Fc > "$backup/database.dump"
test -s "$backup/database.dump"
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/before.txt" 2>&1
docker exec -u postgres flowbridge-vds-test-db-1 psql -X -At -U elevenbot -d elevenbot -c "SELECT jsonb_object_agg(version,sha256) FROM schema_migrations" > "$backup/migrations-before.json"
cd "$release"
# Migration command returns before application/bootstrap startup. Only 069 is new.
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml run --rm --no-deps --pull never migrate </dev/null
docker exec -u postgres flowbridge-vds-test-db-1 psql -X -At -U elevenbot -d elevenbot -c "SELECT jsonb_object_agg(version,sha256) FROM schema_migrations" > "$backup/migrations-after.json"
# No roster/bootstrap, config editing or expiry renewal.
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/after.txt" 2>&1
python3 - "$backup" <<'PY'
import pathlib,json,sys
p=pathlib.Path(sys.argv[1])
def rows(n):return {r['table']:r for x in (p/n).read_text().splitlines() if 'NOTICE:  ROWSET ' in x for r in [json.loads(x.split('NOTICE:  ROWSET ',1)[1])]}
before=rows('before.txt');after=rows('after.txt')
assert len(before)==85 and set(after)==set(before)|{'r108_activity_coverage','meaningful_events','user_activity_first_seen'}
assert all(before[k]==after[k] for k in before if k!='schema_migrations')
assert after['meaningful_events']['rows']==0 and after['user_activity_first_seen']['rows']==0
assert after['r108_activity_coverage']['rows']==1
old=json.loads((p/'migrations-before.json').read_text());new=json.loads((p/'migrations-after.json').read_text())
name='069_meaningful_activity.sql'
import hashlib
digest=hashlib.sha256(pathlib.Path('migrations',name).read_text().encode()).hexdigest()
assert new==dict(old,**{name:digest}) and (name not in old or old[name]==digest)
print('PRESERVED_NON_MIGRATION_TABLES=84; TABLES_RETAINED=85; NEW_TABLES=3; MIGRATION069=VERIFIED; ADDED='+str(int(name not in old)))
PY
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml up -d --no-deps --no-build bot worker miniapp </dev/null
python3 - <<'PY'
import json,pathlib,subprocess
p=pathlib.Path('.');m=json.load(open('release-manifest.json'));expected=json.load(open('source-hashes.json'))
image=subprocess.check_output(['docker','image','inspect','flowbridge-vds-test:'+m['source_head'][:12],'--format','{{.Id}}'],text=True).strip()
code='import pathlib,hashlib\nexpected='+repr(expected)+'\nfor name,digest in expected.items():\n assert hashlib.sha256((pathlib.Path("/app")/name).read_bytes()).hexdigest()==digest,name\nprint("SOURCE_HASHES=PASS")\n'
for svc in ('bot','worker','miniapp'):
 name='flowbridge-vds-test-'+svc+'-1';d=json.loads(subprocess.check_output(['docker','inspect',name]))[0]
 assert d['Image']==image and d['State']['Running'] and d['RestartCount']==0
 assert not any(x['Destination'] in ('/app','/app/src','/app/miniapp') for x in d['Mounts'])
 subprocess.run(['docker','exec','-i',name,'python','-'],input=code.encode(),check=True)
 print('ATTESTED_SERVICE='+svc)
print('DEPLOYED_HEAD='+m['source_head']+'; DEPLOYED_TREE='+m['source_tree']+'; IMAGE='+image)
PY
trap - ERR
date -u +OBSERVED_AT=%FT%TZ
