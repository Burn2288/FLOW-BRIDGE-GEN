cd /root/apps/releases/d808a29a73016dd926a8f45e0ecf274822fc3bd6
umask 077
input=/root/flowbridge-qualification/owner-input
chmod 700 "$input"
chmod 600 "$input/owner-input.json" "$input/bootstrap-approved-owner.py"
backup=/root/flowbridge-qualification/20261202-pre-owner-bootstrap
[[ ! -e $backup ]] || { echo PRE_BOOTSTRAP_BACKUP_ALREADY_EXISTS; exit 79; }
mkdir -m 700 "$backup"
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml stop miniapp bot worker </dev/null
docker exec -u postgres flowbridge-vds-test-db-1 pg_dump -U elevenbot -d elevenbot -Fc > "$backup/database.dump"
test -s "$backup/database.dump"
cp -p .env compose.qualification.yaml "$backup/"
sha256sum "$backup/database.dump" > "$backup/SHA256SUMS"
sha256sum -c "$backup/SHA256SUMS"
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/before-bootstrap.txt" 2>&1
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml run --rm --no-deps -T --user 0:0 -v "$input:/run/owner-input:ro" --entrypoint python migrate /run/owner-input/bootstrap-approved-owner.py /run/owner-input/owner-input.json </dev/null | tee "$backup/bootstrap-result.txt"
grep -q 'BOOTSTRAP=PASS' "$backup/bootstrap-result.txt" || { echo 'BOOTSTRAP_NOT_APPLIED; WRITERS_REMAIN_STOPPED'; exit 82; }
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/after-bootstrap.txt" 2>&1
python3 - <<'PY'
import json,pathlib
p=pathlib.Path('/root/flowbridge-qualification/20261202-pre-owner-bootstrap')
def rows(n):return {r['table']:r for x in (p/n).read_text().splitlines() if 'NOTICE:  ROWSET ' in x for r in [json.loads(x.split('NOTICE:  ROWSET ',1)[1])]}
before=rows('before-bootstrap.txt'); after=rows('after-bootstrap.txt')
expected={'r1_authority_state','r1_admin_members','http_admin_role_events','r1_pilot_state'}
changed={k for k in before if before[k]!=after[k]}
assert changed==expected, 'unexpected table changes during bootstrap'
owner=json.loads(pathlib.Path('/root/flowbridge-qualification/owner-input/owner-input.json').read_text(encoding='utf-8-sig'))
f=pathlib.Path('.env'); lines=[x for x in f.read_text().splitlines() if x.split('=',1)[0].strip() not in ('Global_admin','ACCESS_MODE')]
f.write_text('\n'.join(lines+['Global_admin='+str(owner['global_admin_telegram_id']),'ACCESS_MODE=private'])+'\n')
f.chmod(0o600)
print('BOOTSTRAP_TABLE_DELTA=EXPECTED_4_TABLES_ONLY; EXISTING_FINANCIAL_DATA_UNCHANGED=True; OWNER_CONFIGURATION_WRITTEN_PRIVATELY=True')
PY
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml up -d --no-deps --no-build miniapp </dev/null
