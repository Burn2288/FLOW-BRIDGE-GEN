umask 077
archive=/root/flowbridge-d392088e62dd5225c26ef1e40093acca4a069c45.tar.gz
echo 'fe2468e0571ba40b4356b4f51e9b27d9ebe18751f4d3de9eb40ea3d677b93c1b  /root/flowbridge-d392088e62dd5225c26ef1e40093acca4a069c45.tar.gz' | sha256sum -c -
release=/root/apps/releases/d392088e62dd5225c26ef1e40093acca4a069c45
[[ ! -e $release ]] || exit 79
mkdir -p "$release"
tar -xzf "$archive" -C "$release"
cp /root/apps/releases/d808a29a73016dd926a8f45e0ecf274822fc3bd6/.env "$release/.env"
cp /root/release-manifest.json "$release/release-manifest.json"
chmod 600 "$release/.env"
python3 - "$release" <<'PY'
from pathlib import Path
import sys,hashlib,json
p=Path(sys.argv[1]); f=p/'.env'
disabled={'GENERATION_ENABLED':'false','PAYMENTS_ENABLED':'false','PLATEGA_ENABLED':'false','TELEGRAM_TOPUP_MODE':'off','CLODEX_MUSIC_PILOT_LIVE':'false','FAL_MUSIC_PILOT_LIVE':'false','ANYMODEL_TEST_CHAT_LIVE':'false','ANYMODEL_TEST_IMAGE_LIVE':'false','ANYMODEL_TEST_VIDEO_LIVE':'false','ANYMODEL_TEST_SPEECH_LIVE':'false'}
lines=f.read_text().splitlines(); lines=[x for x in lines if x.split('=',1)[0].strip() not in disabled]
f.write_text('\n'.join(lines+[k+'='+v for k,v in disabled.items()])+'\n')
hashes={str(x.relative_to(p)):hashlib.sha256(x.read_bytes()).hexdigest() for folder in ('src','migrations','assets','miniapp') for x in (p/folder).rglob('*') if x.is_file()}
hashes.update({n:hashlib.sha256((p/n).read_bytes()).hexdigest() for n in ('pyproject.toml','uv.lock')})
(p/'source-hashes.json').write_text(json.dumps(hashes,sort_keys=True))
override='services:\n'
for s in ('migrate','bot','worker','miniapp'):
 override+=f'  {s}:\n    image: flowbridge-vds-test:d392088e62dd\n'
(p/'compose.qualification.yaml').write_text(override)
print('EXACT_CANDIDATE_STAGED=True; SOURCE_FILES='+str(len(hashes)))
PY
cd "$release"
docker build --label org.opencontainers.image.revision=d392088e62dd5225c26ef1e40093acca4a069c45 --label com.flowbridge.source-tree=2abb129eaa4a29a9bd2a520e729e81bf256040b1 -t flowbridge-vds-test:d392088e62dd . > /root/flowbridge-qualification/20261202-c049/build-d392.log 2>&1 || { echo BUILD_FAILED_SEE_PRIVATE_LOG; exit 81; }
docker image inspect flowbridge-vds-test:d392088e62dd --format 'IMAGE={{.Id}} HEAD={{index .Config.Labels "org.opencontainers.image.revision"}} TREE={{index .Config.Labels "com.flowbridge.source-tree"}}'
