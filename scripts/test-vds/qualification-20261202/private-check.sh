python3 - <<'PY'
import json,subprocess,pathlib,urllib.parse,hashlib
root=pathlib.Path('/root/apps/FLOW-BRIDGE-GEN')
def ins(n):return json.loads(subprocess.check_output(['docker','inspect',n]))[0]
def env(d):return dict(x.split('=',1) for x in d['Config']['Env'])
db=ins('flowbridge-vds-test-db-1'); de=env(db)
assert de['POSTGRES_DB']=='elevenbot' and de['POSTGRES_USER']=='elevenbot'
assert not db['HostConfig']['PortBindings']
for svc in ('bot','worker','miniapp'):
 d=ins('flowbridge-vds-test-'+svc+'-1'); e=env(d); u=urllib.parse.urlsplit(e['DATABASE_URL'])
 assert u.hostname=='db' and u.path=='/elevenbot' and u.username=='elevenbot_app'
 assert urllib.parse.unquote(u.password)==de['APP_DB_PASSWORD']
 assert d['Config']['Labels']['com.docker.compose.project']=='flowbridge-vds-test'
 print(svc,'DB_BINDING_MATCH=True', 'generation_enabled='+str(e.get('GENERATION_ENABLED','UNSET')), 'payments_enabled='+str(e.get('PAYMENTS_ENABLED','UNSET')))
 print(svc,'test_profile='+str(e.get('APP_PROFILE','UNSET')), 'global_admin_configured='+str(bool(e.get('Global_admin'))),'bot_token_present='+str(bool(e.get('TELEGRAM_BOT_TOKEN'))))
 for key,expected in [('MINIAPP_URL','https://flowgen.jcmir.ru/'),('ADMIN_MINIAPP_URL','https://admin.flowgen.jcmir.ru/')]:
  print(svc,key+'_matches='+str(e.get(key,'').rstrip('/')==expected.rstrip('/')))
print('SANDBOX_CONTAINER_DB_CREDENTIALS_BINDING=PASS')
for v in ('pgdata','audio','catalogue'):
 n='flowbridge-vds-test_'+v
 d=json.loads(subprocess.check_output(['docker','volume','inspect',n]))[0]
 assert d['Labels']['com.docker.compose.project']=='flowbridge-vds-test'
 print('VOLUME_PROJECT_BINDING',v,'PASS')
for p in (root/'.env',pathlib.Path('/etc/caddy/Caddyfile')):
 print('CONFIG_MODE',p.name,oct(p.stat().st_mode & 0o777))
PY
printf 'VOLUME_SIZES\n'
du -sk /var/lib/docker/volumes/flowbridge-vds-test_{pgdata,audio,catalogue}/_data
printf 'PROJECT_SYSTEMD_NAMES\n'
systemctl list-units --all --no-pager --plain | awk '/flowbridge|elevenbot|darkflow/{print $1,$3,$4}'
printf 'ROOT_CRON_PRESENT='; if crontab -l >/dev/null 2>&1; then echo yes; else echo no; fi
printf 'DB_RUNTIME_ROLE\n'
docker exec -u postgres flowbridge-vds-test-db-1 sh -c 'psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT rolname,rolsuper,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname IN ('"'"'elevenbot'"'"','"'"'elevenbot_app'"'"'); SELECT count(*) FROM users; SELECT count(*) FROM identities;"'
