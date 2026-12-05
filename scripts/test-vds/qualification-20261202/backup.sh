cd /root/apps/FLOW-BRIDGE-GEN
umask 077
backup=/root/flowbridge-qualification/20261202-c049
[[ ! -e $backup ]] || { echo BACKUP_DESTINATION_EXISTS; exit 79; }
mkdir -p "$backup"
chmod 700 /root/flowbridge-qualification "$backup"
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml stop bot worker miniapp
active=$(docker exec -u postgres flowbridge-vds-test-db-1 psql -X -U elevenbot -d elevenbot -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'")
[[ $active == 0 ]] || { echo UNEXPECTED_DB_CONNECTIONS; exit 80; }
cp -p .env compose.yaml compose.miniapp.yaml "$backup/"
cp -p /etc/caddy/Caddyfile "$backup/Caddyfile"
chmod 600 "$backup"/*
tar -czf "$backup/media.tar.gz" -C /var/lib/docker/volumes flowbridge-vds-test_audio/_data flowbridge-vds-test_catalogue/_data
docker exec -u postgres flowbridge-vds-test-db-1 pg_dump -U elevenbot -d elevenbot -Fc > "$backup/database.dump"
test -s "$backup/database.dump"
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d elevenbot < /root/flowbridge-preservation.sql > "$backup/source-before.txt" 2>&1
sha256sum "$backup/database.dump" "$backup/media.tar.gz" > "$backup/SHA256SUMS"
docker exec -u postgres flowbridge-vds-test-db-1 createdb -U elevenbot -O elevenbot flowbridge_restore_20261202
docker exec -i -u postgres flowbridge-vds-test-db-1 pg_restore -U elevenbot -d flowbridge_restore_20261202 --exit-on-error < "$backup/database.dump"
docker exec -i -u postgres flowbridge-vds-test-db-1 psql -X -v ON_ERROR_STOP=1 -U elevenbot -d flowbridge_restore_20261202 < /root/flowbridge-preservation.sql > "$backup/restored-before.txt" 2>&1
diff <(grep 'NOTICE:  ROWSET' "$backup/source-before.txt") <(grep 'NOTICE:  ROWSET' "$backup/restored-before.txt") > "$backup/restore-comparison.txt"
tar -tzf "$backup/media.tar.gz" >/dev/null
sha256sum -c "$backup/SHA256SUMS"
printf 'WRITERS_STOPPED=PASS\nBACKUP_DB_MEDIA_CONFIG=PASS\nISOLATED_RESTORE_ALL_TABLE_FINGERPRINTS=PASS\n'
printf 'TABLES_VERIFIED='; grep -c 'NOTICE:  ROWSET' "$backup/source-before.txt"
du -sk "$backup"
