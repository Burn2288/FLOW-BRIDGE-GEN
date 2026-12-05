python3 - <<'PY'
import json,subprocess
# Never emit the general application/access logs or credential-bearing exceptions.
raw=subprocess.run(['docker','logs','--since','2026-12-02T21:18:17Z','flowbridge-vds-test-miniapp-1'],capture_output=True,text=True,check=True)
keys={'event','probe_id','observed_at','case','scope','origin','platform_reported','sdk_version_reported','init_data_present','signature_valid','approved_owner_verified','current_admin','protected_owner','session_created','client_fields_are_untrusted','native_observation_required','result','standard_signature_and_replay_checks','native_client_observation_required'}
events=[]
for line in raw.stdout.splitlines():
 try:r=json.loads(line)
 except (ValueError,TypeError):continue
 if isinstance(r,dict) and r.get('event') in ('native_launch_probe','native_owner_session_created') and set(r)<=keys:events.append(r)
print(json.dumps({'classification':'SERVER_TELEMETRY_NOT_NATIVE_ACCEPTANCE','events':events},ensure_ascii=True))
PY
