cd /root/apps/releases/d808a29a73016dd926a8f45e0ecf274822fc3bd6
umask 077
python3 - <<'PY'
from pathlib import Path
p=Path('.env')
disable={'CATALOGUE_ENABLED':'false','ANYMODEL_TEST_ENABLED':'false','CLODEX_VIDEO_PILOT':'false','GENERATION_ENABLED':'false','PAYMENTS_ENABLED':'false','TOPUP_MODE':'off','CLODEX_MUSIC_LIVE':'false','FAL_MUSIC_LIVE':'false'}
lines=[x for x in p.read_text().splitlines() if x.split('=',1)[0].strip() not in disable]
p.write_text('\n'.join(lines+[k+'='+v for k,v in disable.items()])+'\n');p.chmod(0o600)
PY
input=/root/flowbridge-qualification/owner-input
chmod 600 "$input/bot-runtime-readiness.py"
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml run --rm --no-deps -T --user 0:0 -v "$input:/run/owner-input:ro" --entrypoint python worker /run/owner-input/bot-runtime-readiness.py /run/owner-input/owner-input.json </dev/null
