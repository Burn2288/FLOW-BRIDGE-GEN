umask 077
# One authorized test-VDS build; no configuration/expiry change or cutover.
python3 - <<'PY'
import json,pathlib,subprocess,hashlib,tarfile,shutil
m=json.load(open('/root/flowbridge-wave04-manifest.json'))
head=m['source_head'];tree=m['source_tree']
assert len(head)==40 and all(c in '0123456789abcdef' for c in head)
assert len(tree)==40 and all(c in '0123456789abcdef' for c in tree)
archive=pathlib.Path('/root')/m['archive'];assert archive.name=='flowbridge-'+head+'.tar.gz'
assert hashlib.sha256(archive.read_bytes()).hexdigest()==m['archive_sha256']
active=pathlib.Path(subprocess.check_output(['docker','inspect','flowbridge-vds-test-bot-1','--format','{{index .Config.Labels "com.docker.compose.project.working_dir"}}'],text=True).strip())
assert active.parent==pathlib.Path('/root/apps/releases')
# Required before extraction/build: reserve build peak, source copy and DB backup.
current=json.loads(subprocess.check_output(['docker','inspect','flowbridge-vds-test-bot-1']))[0]
image_size=json.loads(subprocess.check_output(['docker','image','inspect',current['Image']]))[0]['Size']
db_size=int(subprocess.check_output(['docker','exec','-u','postgres','flowbridge-vds-test-db-1','psql','-X','-At','-U','elevenbot','-d','elevenbot','-c',"SELECT pg_database_size(current_database())"]))
required=max(4*1024**3,3*image_size+2*db_size+2*archive.stat().st_size+512*1024**2)
free=shutil.disk_usage(active.parent).free
print('RELEASE_SPACE_FREE_BYTES='+str(free)+'; REQUIRED_BYTES='+str(required),flush=True)
assert free>=required,'RELEASE_SPACE_INSUFFICIENT: stop before build; retain DB/volumes/backups/current and rollback images'
p=pathlib.Path('/root/apps/releases')/head;assert not p.exists();p.mkdir(mode=0o700)
with tarfile.open(archive) as tar:tar.extractall(p,filter='data')
# data filter omits directory modes; umask077 would otherwise block UID10001.
for directory in p.rglob('*'):
 if directory.is_dir():directory.chmod(0o755)
import shutil
shutil.copyfile(active/'.env',p/'.env');(p/'.env').chmod(0o600)
assert (p/'.env').read_bytes()==(active/'.env').read_bytes()
(p/'release-manifest.json').write_text(json.dumps(m))
hashes={str(x.relative_to(p)):hashlib.sha256(x.read_bytes()).hexdigest() for folder in ('src','migrations','assets','miniapp') for x in (p/folder).rglob('*') if x.is_file()}
hashes.update({n:hashlib.sha256((p/n).read_bytes()).hexdigest() for n in ('pyproject.toml','uv.lock')})
(p/'source-hashes.json').write_text(json.dumps(hashes))
override='services:\n'
for svc in ('migrate','bot','worker','miniapp'):override+=f'  {svc}:\n    image: flowbridge-vds-test:{head[:12]}\n'
(p/'compose.qualification.yaml').write_text(override)
with open('/root/flowbridge-qualification/wave04-build.log','wb') as log:
 subprocess.run(['docker','build','--no-cache','--label','org.opencontainers.image.revision='+head,'--label','com.flowbridge.source-tree='+tree,'-t','flowbridge-vds-test:'+head[:12],'.'],cwd=p,stdout=log,stderr=subprocess.STDOUT,check=True)
subprocess.run(['docker','run','--rm','--network','none','--entrypoint','python','flowbridge-vds-test:'+head[:12],'-c','import elevenbot,miniapp;print("UNPRIVILEGED_IMAGE_IMPORT=PASS")'],check=True)
print('WAVE04_BUILD=PASS; CONFIG_BYTES_PRESERVED=PASS; SCHEMA_APPLIED=NONE_AT_BUILD')
PY
