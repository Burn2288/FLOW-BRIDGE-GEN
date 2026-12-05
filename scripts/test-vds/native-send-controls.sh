umask 077
head=$(python3 -c "import json;print(json.load(open('/root/flowbridge-native-manifest.json'))['source_head'])")
[[ $head =~ ^[0-9a-f]{40}$ ]] || exit 78
cd /root/apps/releases/$head
marker=/root/flowbridge-qualification/native-controls-${head:0:12}.sent
[[ ! -e $marker ]] || { echo OWNER_CONTROLS_ALREADY_SENT; exit 79; }
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml -f compose.qualification.yaml run --rm --no-deps -T --user 0:0 -v /root/flowbridge-qualification/owner-input/owner-input.json:/run/owner-input.json:ro -v "$PWD/scripts/test-vds/native-owner-controls.py:/run/native-owner-controls.py:ro" --entrypoint python worker /run/native-owner-controls.py /run/owner-input.json </dev/null
date -u +%FT%TZ > "$marker"
