set -Eeuo pipefail
umask 077
head=$(python3 -c "import json;print(json.load(open('/root/flowbridge-wave04-manifest.json'))['source_head'])")
[[ $head =~ ^[0-9a-f]{40}$ ]] || exit 78
release=/root/apps/releases/$head
active_release=$(docker inspect flowbridge-vds-test-bot-1 --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
[[ $active_release =~ ^/root/apps/releases/[0-9a-f]{40}$ && $active_release != "$release" ]] || exit 78
backup=/root/flowbridge-qualification/r113-pre-${head:0:12}-$(date -u +%Y%m%dT%H%M%SZ)
[[ ! -e $backup ]] || exit 79
free=$(df --output=avail -B1 /root/apps/releases | tail -1)
db_size=$(docker exec -u postgres flowbridge-vds-test-db-1 psql -X -At -U elevenbot -d elevenbot -c 'SELECT pg_database_size(current_database())')
(( free >= db_size * 2 + 536870912 )) || { echo BACKUP_SPACE_INSUFFICIENT; exit 78; }
legacy_pending=$(docker exec -u postgres flowbridge-vds-test-db-1 psql -X -At -U elevenbot -d elevenbot -c "SELECT count(*) FROM telegram_broadcast_deliveries d JOIN telegram_broadcasts b ON b.id=d.broadcast_id WHERE b.state='running' AND d.status IN ('pending','sending')")
(( legacy_pending == 0 )) || { echo ACTIVE_LEGACY_COMMUNICATIONS_BLOCK_CUTOVER; exit 78; }
mkdir -m 700 "$backup"
docker exec -u postgres flowbridge-vds-test-db-1 psql -X -At -U elevenbot -d elevenbot -c "SELECT jsonb_object_agg(name,cols) FROM (SELECT c.relname AS name,jsonb_agg(a.attname ORDER BY a.attnum) AS cols FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace JOIN pg_attribute a ON a.attrelid=c.oid WHERE n.nspname='public' AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped GROUP BY c.relname) x" > "$backup/schema-before.json"
# Preserve every old column and rowset, including R1-12 provider tables and legal/consent history.
python3 - "$backup" <<'PY'
import json,pathlib,re,sys
p=pathlib.Path(sys.argv[1]);tables=json.loads((p/'schema-before.json').read_text())
assert len(tables)==129, len(tables)
sql=["BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY; SET LOCAL statement_timeout='30s'; SET LOCAL work_mem='4MB'; SET LOCAL timezone='UTC'; DO $fingerprint$ DECLARE n bigint; h text; BEGIN"]
for table,columns in sorted(tables.items()):
 assert re.fullmatch('[a-z][a-z0-9_]*',table) and all(re.fullmatch('[a-z][a-z0-9_]*',c) for c in columns)
 selection=','.join('"'+c+'"' for c in columns)
 query=f"""SELECT count(*),md5(coalesce(string_agg(h, '' ORDER BY h),'')) FROM (SELECT md5(to_jsonb(t)::text) h FROM (SELECT {selection} FROM public."{table}") t) x"""
 sql.append(f"""IF pg_total_relation_size('public."{table}"'::regclass)>67108864 THEN RAISE EXCEPTION 'qualification relation budget exceeded'; END IF;""")
 sql.append("EXECUTE '"+query.replace("'","''")+"' INTO n,h; RAISE NOTICE 'ROWSET %',jsonb_build_object('table','"+table+"','rows',n,'md5',h);")
sql.append('END; $fingerprint$; COMMIT;')
(p/'preservation.sql').write_text(chr(10).join(sql)+chr(10))
PY
cmp "$active_release/.env" "$release/.env"
cd "$active_release"
# Stop writers only for backup and exact before/after preservation comparison.
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml stop bot worker miniapp </dev/null
rollback() { cd "$active_release"; docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml up -d --no-deps --no-build bot worker miniapp </dev/null; }
trap rollback ERR
docker exec -u postgres flowbridge-vds-test-db-1 pg_dump -U elevenbot -d elevenbot -Fc > "$backup/database.dump"
test -s "$backup/database.dump"
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < "$backup/preservation.sql" > "$backup/before.txt" 2>&1
docker exec -u postgres flowbridge-vds-test-db-1 psql -X -At -U elevenbot -d elevenbot -c "SELECT jsonb_object_agg(version,sha256) FROM schema_migrations" > "$backup/migrations-before.json"
cd "$release"
# Migration command returns before application/bootstrap startup. Only 077 is new.
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml run --rm --no-deps --pull never migrate </dev/null
docker exec -u postgres flowbridge-vds-test-db-1 psql -X -At -U elevenbot -d elevenbot -c "SELECT jsonb_object_agg(version,sha256) FROM schema_migrations" > "$backup/migrations-after.json"
# Preserve all existing rowsets before starting application processes; default catalog_revision=0 on existing provider_registry_heads is expected if rows exist.
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < "$backup/preservation.sql" > "$backup/after.txt" 2>&1
python3 - "$backup" <<'PY'
import pathlib,json,sys,hashlib,subprocess,re
p=pathlib.Path(sys.argv[1])
def rows(n):return {r['table']:r for x in (p/n).read_text().splitlines() if 'NOTICE:  ROWSET ' in x for r in [json.loads(x.split('NOTICE:  ROWSET ',1)[1])]}
before=rows('before.txt');after=rows('after.txt')
assert set(before)==set(after) and len(before)==129
# preservation.sql selects only pre-existing columns, so all non-schema_migrations tables match identically.
assert all(before[k]==after[k] for k in before if k!='schema_migrations')
old=json.loads((p/'migrations-before.json').read_text());new=json.loads((p/'migrations-after.json').read_text())
added={name:hashlib.sha256(pathlib.Path('migrations',name).read_text().encode()).hexdigest() for name in ('077_r113_provider_catalog.sql',)}
assert not set(added)&set(old) and new==dict(old,**added)
query="SELECT jsonb_object_agg(name,cols) FROM (SELECT c.relname AS name,jsonb_agg(a.attname ORDER BY a.attnum) AS cols FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace JOIN pg_attribute a ON a.attrelid=c.oid WHERE n.nspname='public' AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped GROUP BY c.relname) x"
after_schema=json.loads(subprocess.check_output(['docker','exec','-u','postgres','flowbridge-vds-test-db-1','psql','-X','-At','-U','elevenbot','-d','elevenbot','-c',query]))
original=json.loads((p/'schema-before.json').read_text())
new_tables={'provider_catalog_models'}
assert new_tables and not new_tables&set(original)
assert set(after_schema)==set(original)|new_tables and len(after_schema)==130
for table,columns in original.items():
 if table=='provider_registry_heads':
  assert after_schema[table]==columns+['catalog_revision'], (table, after_schema[table])
 else:
  assert after_schema[table]==columns, table
for table in sorted(new_tables):
 assert re.fullmatch('[a-z][a-z0-9_]*',table)
 count=subprocess.check_output(['docker','exec','-u','postgres','flowbridge-vds-test-db-1','psql','-X','-At','-U','elevenbot','-d','elevenbot','-c','SELECT count(*) FROM '+table]).strip()
 assert count==b'0',table
print('PRESERVED_OLD_ROWSETS=128; OLD_TABLES=129; NEW_TABLES=1; NEW_COLUMNS=provider_registry_heads.catalog_revision; MIGRATION077=VERIFIED; NO_CATALOG_HISTORY_FABRICATED=PASS')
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
