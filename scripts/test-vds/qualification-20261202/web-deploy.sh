cd /root/apps/releases/c04968956aa3e42665e9ed957be6b53bc53b91ba
python3 - <<'PY'
from pathlib import Path
p=Path('.env'); disable={'TOPUP_MODE':'off','CLODEX_MUSIC_LIVE':'false','FAL_MUSIC_LIVE':'false'}
lines=[x for x in p.read_text().splitlines() if x.split('=',1)[0].strip() not in disable]
p.write_text('\n'.join(lines+[k+'='+v for k,v in disable.items()])+'\n')
PY
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml up -d --no-deps --no-build miniapp </dev/null
python3 - <<'PY'
import json,subprocess,pathlib
p=pathlib.Path('.'); expected=json.loads((p/'source-hashes.json').read_text())
code='import pathlib,hashlib,json,elevenbot,miniapp\nexpected='+repr(expected)+'\n'
code+='\nfor name,digest in expected.items():\n assert hashlib.sha256((pathlib.Path("/app")/name).read_bytes()).hexdigest()==digest,name\n'
code+='assert elevenbot.__file__.startswith("/app/src/")\nassert miniapp.__file__.startswith("/app/miniapp/")\nprint("RUNNING_IMAGE_SOURCE_HASHES=PASS; FILES="+str(len(expected)))\n'
subprocess.run(['docker','exec','-i','flowbridge-vds-test-miniapp-1','python','-'],input=code.encode(),check=True)
image=subprocess.check_output(['docker','image','inspect','flowbridge-vds-test:c04968956aa3','--format','{{.Id}}']).decode().strip()
d=json.loads(subprocess.check_output(['docker','inspect','flowbridge-vds-test-miniapp-1']))[0]
assert d['Image']==image
assert not any(m['Destination'] in ('/app','/app/src','/app/miniapp') for m in d['Mounts'])
print('RUNNING_CONTAINER_IMAGE='+image)
print('DEPLOYED_HEAD=c04968956aa3e42665e9ed957be6b53bc53b91ba; DEPLOYED_TREE=71fefacd9bd0f4c47ef1194c0465c69239ee868a')
caddy=pathlib.Path('/etc/caddy/Caddyfile'); old=caddy.read_text()
assert old.count('reverse_proxy')==1 and 'flowgen.jcmir.ru' in old
# Preserve the existing single project site and add only its approved admin name.
if 'admin.flowgen.jcmir.ru' not in old:
 assert old.count('flowgen.jcmir.ru')==1
 caddy.write_text(old.replace('flowgen.jcmir.ru {','flowgen.jcmir.ru, admin.flowgen.jcmir.ru {',1))
PY
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile > /root/flowbridge-qualification/20261202-c049/caddy-validate.log 2>&1
systemctl reload caddy
printf 'CADDY_CONFIG_VALIDATED_AND_RELOADED=PASS\n'
docker inspect flowbridge-vds-test-miniapp-1 --format 'STATE={{.State.Status}} RESTARTS={{.RestartCount}}'
