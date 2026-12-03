python3 - <<'PYREMOTE'
import json,subprocess
head=json.load(open('/root/flowbridge-wave04-manifest.json'))['source_head'];image='flowbridge-vds-test:'+head[:12]
code="import os,sys,pathlib;print('UID',os.getuid());print('PYTHON',sys.executable);print('SRC_MODE',oct(pathlib.Path('/app/src').stat().st_mode));import elevenbot;print('IMPORT=PASS')"
r=subprocess.run(['docker','run','--rm','--network','none','--entrypoint','python',image,'-c',code],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
print(r.stdout[-3000:]);print('IMPORT_EXIT='+str(r.returncode))
PYREMOTE
