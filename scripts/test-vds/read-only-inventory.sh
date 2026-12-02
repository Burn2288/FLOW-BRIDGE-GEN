#!/usr/bin/env bash
# Reviewed read-only inventory for the sole owner-authorized sandbox.
set -euo pipefail
[[ $(id -un) == root && $(hostname -s) == vps45293 ]] || {
  echo 'BLOCKED: wrong executor/target; no inventory performed.' >&2; exit 78;
}
project=/root/apps/FLOW-BRIDGE-GEN
compose_project=flowbridge-vds-test
printf 'EVIDENCE_CLASS=VDS_RUNTIME\nOBSERVED_AT=%s\n' "$(date -u +%FT%TZ)"
printf 'HOST_IDENTITY=root/vps45293\nKERNEL=%s\n' "$(uname -srm)"
if [[ -r /etc/os-release ]]; then
  . /etc/os-release
  printf 'OS_ID=%s\nOS_VERSION=%s\n' "${ID:-unknown}" "${VERSION_ID:-unknown}"
fi
printf 'CPU_COUNT=%s\n' "$(getconf _NPROCESSORS_ONLN)"
awk '/^(MemTotal|MemAvailable|SwapTotal|SwapFree):/{print $1 " " $2 " " $3}' /proc/meminfo
df -Pk / | awk 'NR==2 {printf "ROOT_KIB total=%s used=%s available=%s percent=%s\n",$2,$3,$4,$5}'
for tool in docker caddy git psql pg_dump pg_restore; do
  if command -v "$tool" >/dev/null; then printf 'TOOL_%s=PRESENT\n' "$tool"; else printf 'TOOL_%s=ABSENT\n' "$tool"; fi
done
if command -v docker >/dev/null; then
  docker --version
  docker compose version || true
  printf 'RUNNING_CONTAINERS_TOTAL='; docker ps -q | wc -l
  printf 'TARGET_CONTAINERS_BEGIN\n'
  docker ps -a --filter "label=com.docker.compose.project=$compose_project" \
    --format '{{.Names}} {{.Image}} {{.Status}} {{.Ports}}'
  printf 'TARGET_CONTAINERS_END\n'
fi
if command -v caddy >/dev/null; then caddy version; fi
if command -v systemctl >/dev/null; then
  printf 'CADDY_SYSTEMD='; systemctl is-active caddy || true
fi
printf 'LISTENING_TCP_BEGIN\n'
if command -v ss >/dev/null; then ss -ltn; fi
printf 'LISTENING_TCP_END\n'
if [[ -d $project ]]; then
  printf 'EXPECTED_PROJECT_PATH=PRESENT\n'
  if git -C "$project" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    printf 'PROJECT_GIT_HEAD='; git -C "$project" rev-parse HEAD
    printf 'PROJECT_GIT_TREE='; git -C "$project" rev-parse 'HEAD^{tree}'
    printf 'PROJECT_CHANGED_PATH_COUNT='; git -C "$project" status --porcelain | wc -l
  else
    printf 'PROJECT_GIT_IDENTITY=NOT_AVAILABLE; verify artifact manifest and running image identity separately\n'
  fi
else
  printf 'EXPECTED_PROJECT_PATH=ABSENT; actual path requires local coordinator review\n'
fi
printf 'DATABASE_AND_RUNTIME_ACL=NOT_RUN; use reviewed DB summary after ownership/credential binding\n'
printf 'BOT_BINDING_BACKUPS_MEDIA=NOT_RUN; inspect privately without env/log dumps\n'
printf 'INVENTORY_ONLY=NO_DEPLOY_NO_MIGRATION_NO_RESTART\n'
