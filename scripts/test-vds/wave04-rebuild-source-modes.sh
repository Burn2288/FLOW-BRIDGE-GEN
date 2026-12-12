umask 077
python3 - <<'PYREMOTE'
import json,pathlib,subprocess
m=json.load(open('/root/flowbridge-wave04-manifest.json'));p=pathlib.Path('/root/apps/releases')/m['source_head']
# Restore public tracked source directories to Git tree mode. Private files untouched.
for folder in ('src','migrations','assets','miniapp'):
 for d in [p/folder,*(p/folder).rglob('*')]:
  if d.is_dir():d.chmod(0o755)
with open('/root/flowbridge-qualification/wave04-build-retry.log','wb') as log:
 subprocess.run(['docker','build','--no-cache','--label','org.opencontainers.image.revision='+m['source_head'],'--label','com.flowbridge.source-tree='+m['source_tree'],'-t','flowbridge-vds-test:'+m['source_head'][:12],'.'],cwd=p,stdout=log,stderr=subprocess.STDOUT,check=True)
subprocess.run(['docker','run','--rm','--network','none','--entrypoint','python','flowbridge-vds-test:'+m['source_head'][:12],'-c','import elevenbot,miniapp;print("UNPRIVILEGED_IMAGE_IMPORT=PASS")'],check=True)
print('PUBLIC_SOURCE_DIRECTORY_MODES=RESTORED; PRIVATE_CONFIG=UNTOUCHED')
PYREMOTE
