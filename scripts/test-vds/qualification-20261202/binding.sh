cd /root/apps/FLOW-BRIDGE-GEN
printf 'COMPOSE_FILES\n'
docker inspect flowbridge-vds-test-db-1 --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}} {{index .Config.Labels "com.docker.compose.project.config_files"}}'
printf 'MOUNTS\n'
for container in flowbridge-vds-test-db-1 flowbridge-vds-test-bot-1 flowbridge-vds-test-worker-1 flowbridge-vds-test-miniapp-1; do
  docker inspect "$container" --format '{{.Name}} image={{.Image}} {{range .Mounts}}{{.Type}}:{{.Source}}:{{.Destination}} {{end}}'
done
printf 'PROJECT_FILES\n'
find . -maxdepth 2 -type f \( -name '*compose*' -o -name '*.env' -o -name '*backup*' \) -printf '%p\n'
printf 'DB_METADATA\n'
docker exec -u postgres flowbridge-vds-test-db-1 sh -c 'psql -X -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT current_database(), current_user, pg_database_size(current_database()); SELECT version FROM schema_migrations ORDER BY version;"'
printf 'CADDY_ROUTE_SUMMARY\n'
python3 - <<'PY'
import pathlib,re
p=pathlib.Path('/etc/caddy/Caddyfile')
t=p.read_text()
print('config_exists=',p.exists())
for line in t.splitlines():
 if re.search(r'flowgen\.jcmir\.ru|reverse_proxy|bind|tls|root|file_server',line):
  if any(k in line.lower() for k in ('token','password','secret','key')): print('REDACTED_SECRET_DIRECTIVE')
  else: print(line)
PY
