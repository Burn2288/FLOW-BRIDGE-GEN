"""Read-only public qualification: no authentication, mutation, or TLS bypass."""
import argparse
import concurrent.futures
import datetime
import json
import os
from pathlib import Path
import subprocess
import urllib.parse

OUT = Path(__file__).resolve().parent
HOSTS = ('flowgen.jcmir.ru', 'admin.flowgen.jcmir.ru')
EXPECTED_IP = '103.65.231.24'


def dns(host):
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        result = subprocess.run(['getent', 'ahostsv4', host], capture_output=True, text=True, timeout=12)
        addresses = sorted({line.split()[0] for line in result.stdout.splitlines() if line.split()})
        return dict(host=host, started_at=started, exit_code=result.returncode, addresses=addresses,
                    expected_ipv4=EXPECTED_IP, expected_matches=addresses == [EXPECTED_IP], stderr=result.stderr)
    except subprocess.TimeoutExpired:
        return dict(host=host, started_at=started, error='system DNS lookup exceeded 12 seconds')


def probe(url, *, direct=False):
    parsed = urllib.parse.urlsplit(url)
    suffix = parsed.path.strip('/').replace('/', '-') or 'root'
    slug = f'public-{"direct" if direct else "proxy"}-{parsed.hostname}-{parsed.scheme}-{suffix}'
    headers = OUT / (slug + '-headers.txt')
    body = OUT / (slug + '-body.txt')
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    command = ['curl', '--ipv4', *(['--noproxy', '*'] if direct else []), '--request', 'GET', '--proto', '=http,https',
               '--connect-timeout', '5', '--max-time', '10', '--max-filesize', '262144',
               '--silent', '--show-error', '--dump-header', str(headers), '--output', str(body),
               '--write-out', '%{json}', url]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=12)
        # Header values/statuses are preserved; normalize CRLF/trailing spaces
        # for reviewable text artifacts. Response bodies remain byte-exact.
        if headers.exists() and headers.stat().st_size:
            headers.write_text('\n'.join(line.rstrip() for line in headers.read_text().splitlines()).rstrip() + '\n')
        metrics = json.loads(completed.stdout) if completed.stdout else {}
        # Curl metrics can contain environment-local paths; keep only observation fields.
        fields = ('http_code', 'ssl_verify_result',
                  'time_namelookup', 'time_connect', 'time_appconnect', 'time_total',
                  'size_download', 'num_redirects', 'url_effective', 'exitcode', 'errormsg')
        selected = {key: metrics.get(key) for key in fields if key in metrics}
        observed_http = completed.returncode == 0 and int(metrics.get('http_code', 0)) > 0
        proxy_failure = not direct and body.exists() and 'upstream connect error' in body.read_text(errors='replace')
        classification = 'BLOCKED_PROXY_UPSTREAM_FAILURE' if proxy_failure else 'VDS_REAL_HTTP' if observed_http else 'BLOCKED_NO_PUBLIC_HTTP_RESPONSE'
        return dict(url=url, started_at=started, method='GET', auth='NONE', direct_no_proxy=direct, transport='DIRECT' if direct else 'CONFIGURED_HTTPS_PROXY',
                    tls_validation='DEFAULT_TRUST_REQUIRED_NO_INSECURE_FLAGS',
                    curl_exit_code=completed.returncode, stderr=completed.stderr.strip(), metrics=selected,
                    classification=classification,
                    headers_file=headers.name if headers.exists() and headers.stat().st_size else None,
                    body_file=body.name if body.exists() and body.stat().st_size else None)
    except subprocess.TimeoutExpired:
        return dict(url=url, started_at=started, method='GET', classification='BLOCKED',
                    error='curl subprocess exceeded 12 seconds')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--direct', action='store_true', help='diagnostic direct path; bypasses only the environment proxy, never DNS or TLS checks')
    args = parser.parse_args()
    urls = [f'https://{host}{suffix}' for host in HOSTS for suffix in ('/', '/healthz', '/api/v1/session')]
    urls += [f'http://{host}/' for host in HOSTS]
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        addresses = list(executor.map(dns, HOSTS))
        observations = list(executor.map(lambda url: probe(url, direct=args.direct), urls))
    result = dict(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  candidate_head=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
                  candidate_tree=subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], text=True).strip(),
                  deployed_identity='NOT_ESTABLISHED_REQUIRES_VDS_RUNTIME_EVIDENCE',
                  evidence_scope='READ_ONLY_PUBLIC_DNS_AND_NETWORK_OBSERVATIONS_NOT_NATIVE',
                  system_resolver='getent ahostsv4; no DNS override',
                  transport=('curl IPv4 direct --noproxy *' if args.direct else 'curl IPv4 using existing configured proxy') + '; system CA trust; no -k; no redirect following',
                  configured_proxy_variables_present=[key for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY') if os.environ.get(key)],
                  dns=addresses, http=observations)
    (OUT / ('public-direct-observations.json' if args.direct else 'public-observations.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
