umask 077
# Run through the reviewed SSH wrapper. Manifest/archive contain tracked source only.
eval "$(python3 - <<'PY'
import json,re,shlex
m=json.load(open('/root/flowbridge-native-manifest.json'))
for k in ('source_head','source_tree'):
 assert re.fullmatch('[0-9a-f]{40}',m[k])
assert re.fullmatch('[0-9a-f]{64}',m['archive_sha256'])
for k,v in m.items():
 if k in ('source_head','source_tree','archive_sha256'):print(k+'='+shlex.quote(v))
PY
)"
archive=/root/flowbridge-$source_head.tar.gz
echo "$archive_sha256  $archive" | sha256sum -c -
release=/root/apps/releases/$source_head
[[ ! -e $release ]] || exit 79
mkdir -m 700 "$release"
tar -xzf "$archive" -C "$release"
active_release=$(docker inspect flowbridge-vds-test-bot-1 --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
[[ $active_release =~ ^/root/apps/releases/[0-9a-f]{40}$ ]] || exit 78
cp "$active_release/.env" "$release/.env"
cp /root/flowbridge-native-manifest.json "$release/release-manifest.json"
python3 - "$release" "$source_head" <<'PY'
from pathlib import Path
import sys,hashlib,json,time
p=Path(sys.argv[1]); f=p/'.env'
flags={'R1_NATIVE_PROBE_ENABLED':'true','R1_NATIVE_PROBE_UNTIL':str(int(time.time())+86400)}
lines=[x for x in f.read_text().splitlines() if x.split('=',1)[0].strip() not in flags]
f.write_text('\n'.join(lines+[k+'='+v for k,v in flags.items()])+'\n');f.chmod(0o600)
hashes={str(x.relative_to(p)):hashlib.sha256(x.read_bytes()).hexdigest() for folder in ('src','migrations','assets','miniapp') for x in (p/folder).rglob('*') if x.is_file()}
hashes.update({n:hashlib.sha256((p/n).read_bytes()).hexdigest() for n in ('pyproject.toml','uv.lock')})
(p/'source-hashes.json').write_text(json.dumps(hashes,sort_keys=True))
override='services:\n'
for s in ('migrate','bot','worker','miniapp'):override+=f'  {s}:\n    image: flowbridge-vds-test:{sys.argv[2][:12]}\n'
(p/'compose.qualification.yaml').write_text(override)
print('STAGED_SOURCE_FILES='+str(len(hashes)))
PY
cd "$release"
docker build --label org.opencontainers.image.revision="$source_head" --label com.flowbridge.source-tree="$source_tree" -t "flowbridge-vds-test:${source_head:0:12}" . > /root/flowbridge-qualification/native-build.log 2>&1 || { echo BUILD_FAILED_SEE_PRIVATE_LOG; exit 81; }
docker image inspect "flowbridge-vds-test:${source_head:0:12}" --format 'IMAGE={{.Id}} HEAD={{index .Config.Labels "org.opencontainers.image.revision"}} TREE={{index .Config.Labels "com.flowbridge.source-tree"}}'
