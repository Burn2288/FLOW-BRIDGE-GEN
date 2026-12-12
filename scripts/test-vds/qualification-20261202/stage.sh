umask 077
archive=/root/flowbridge-c04968956aa3e42665e9ed957be6b53bc53b91ba.tar.gz
echo '52289f4a5ca72dc63213397da15269d7763208846b8387884753eeb5597c0805  /root/flowbridge-c04968956aa3e42665e9ed957be6b53bc53b91ba.tar.gz' | sha256sum -c -
release=/root/apps/releases/c04968956aa3e42665e9ed957be6b53bc53b91ba
[[ ! -e $release ]] || exit 79
mkdir -p "$release"
tar -xzf "$archive" -C "$release"
cp /root/apps/FLOW-BRIDGE-GEN/.env "$release/.env"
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
 override+=f'  {s}:\n    image: flowbridge-vds-test:c04968956aa3\n'
(p/'compose.qualification.yaml').write_text(override)
print('EXACT_CANDIDATE_STAGED=True; SOURCE_FILES='+str(len(hashes)))
PY
cd "$release"
docker build --label org.opencontainers.image.revision=c04968956aa3e42665e9ed957be6b53bc53b91ba --label com.flowbridge.source-tree=71fefacd9bd0f4c47ef1194c0465c69239ee868a -t flowbridge-vds-test:c04968956aa3 . > /root/flowbridge-qualification/20261202-c049/build.log 2>&1 || { echo BUILD_FAILED_SEE_PRIVATE_LOG; exit 81; }
docker image inspect flowbridge-vds-test:c04968956aa3 --format 'IMAGE={{.Id}} HEAD={{index .Config.Labels "org.opencontainers.image.revision"}} TREE={{index .Config.Labels "com.flowbridge.source-tree"}}'
