python3 - <<'PYREMOTE'
import json,pathlib,subprocess,stat
m=json.load(open('/root/flowbridge-wave04-manifest.json'));p=pathlib.Path('/root/apps/releases')/m['source_head']
for n in ('src','src/elevenbot','src/elevenbot/__init__.py','miniapp','miniapp/__init__.py'):
 q=p/n;print('HOST_MODE',n,oct(q.stat().st_mode & 0o777))
code="import pathlib;[(print(str(q),oct(q.stat().st_mode&0o777))) for q in map(pathlib.Path,['/app','/app/src','/app/src/elevenbot','/app/src/elevenbot/__init__.py','/app/miniapp'])]"
subprocess.run(['docker','run','--rm','--network','none','--user','0:0','--entrypoint','python','flowbridge-vds-test:'+m['source_head'][:12],'-c',code],check=True)
PYREMOTE
