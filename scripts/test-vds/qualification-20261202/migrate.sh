cd /root/apps/releases/c04968956aa3e42665e9ed957be6b53bc53b91ba
backup=/root/flowbridge-qualification/20261202-c049
chmod 644 /root/flowbridge-qualify-migration.py
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml run --rm --no-deps -T -v /root/flowbridge-qualify-migration.py:/run/qualify.py:ro --entrypoint python migrate /run/qualify.py flowbridge_restore_20261202 </dev/null
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d flowbridge_restore_20261202 < /root/flowbridge-preservation.sql > "$backup/restored-after-upgrade.txt" 2>&1
python3 - <<'PY'
import json,pathlib
p=pathlib.Path('/root/flowbridge-qualification/20261202-c049')
def rows(n):return {r['table']:r for x in (p/n).read_text().splitlines() if 'NOTICE:  ROWSET ' in x for r in [json.loads(x.split('NOTICE:  ROWSET ',1)[1])]}
before=rows('source-before.txt'); after=rows('restored-after-upgrade.txt')
assert all(after[k]==v for k,v in before.items() if k!='schema_migrations')
print('ISOLATED_UPGRADE_EXISTING_TABLE_PRESERVATION=PASS; tables='+str(len(before)-1))
PY
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml run --rm --no-deps -T -v /root/flowbridge-qualify-migration.py:/run/qualify.py:ro --entrypoint python migrate /run/qualify.py elevenbot </dev/null
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/source-after-upgrade.txt" 2>&1
python3 - <<'PY'
import json,pathlib
p=pathlib.Path('/root/flowbridge-qualification/20261202-c049')
def rows(n):return {r['table']:r for x in (p/n).read_text().splitlines() if 'NOTICE:  ROWSET ' in x for r in [json.loads(x.split('NOTICE:  ROWSET ',1)[1])]}
before=rows('source-before.txt'); after=rows('source-after-upgrade.txt')
assert all(after[k]==v for k,v in before.items() if k!='schema_migrations')
assert after==rows('restored-after-upgrade.txt')
print('VDS_UPGRADE_PRESERVATION=PASS; SOURCE_AND_RESTORED_EQUAL=PASS; EXISTING_TABLES='+str(len(before)-1))
print('PRE067_RECEIPTS='+str(after['r1_mutation_receipts']['rows']))
PY
