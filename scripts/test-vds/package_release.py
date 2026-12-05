"""Package tracked exact-SHA source, never checkout credentials or local secrets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

HEX = re.compile(r'[0-9a-f]{40}\Z')
PRIVATE_NAMES = {'.env', '.git-credentials', '.netrc', '.npmrc', '.pypirc', 'runtime.env', 'migration.env',
                 'database.env', 'id_rsa', 'id_ed25519', 'flowbridge_test'}


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args])


def package(repo, sha, expected_tree, destination):
    if not HEX.fullmatch(sha) or not HEX.fullmatch(expected_tree):
        raise ValueError('Exact full lowercase commit SHA and tree SHA are required')
    repo = Path(repo).resolve()
    if git(repo, 'cat-file', '-t', sha).strip() != b'commit':
        raise ValueError('Target must be a commit')
    tree = git(repo, 'rev-parse', sha + '^{tree}').decode().strip()
    if tree != expected_tree:
        raise ValueError('TREE_MISMATCH')
    names = git(repo, 'ls-tree', '-r', '--name-only', '-z', sha).decode().split('\0')
    for name in filter(None, names):
        parts = Path(name).parts
        if any(p in {'.git', '.ssh', '.aws', '.codex'} for p in parts) or Path(name).name in PRIVATE_NAMES or name.endswith(('.pem', '.key', '.p12', '.pfx')):
            raise ValueError('PRIVATE_PATH_REFUSED: ' + name)
    destination = Path(destination).resolve()
    if destination.is_relative_to(repo):
        raise ValueError('Destination must be outside the source checkout')
    if destination.exists():
        raise ValueError('Destination must be new; no files overwritten')
    destination.mkdir(mode=0o700, parents=True)
    archive = destination / ('flowbridge-' + sha + '.tar.gz')
    # git archive includes only tracked commit content, never .git/remotes/hooks,
    # local .env, SSH keys, current worktree edits or the caller GitHub token.
    subprocess.run(['git', '-C', str(repo), 'archive', '--format=tar.gz',
                    '--output=' + str(archive), sha], check=True)
    os.chmod(archive, 0o600)
    result = {'source_head': sha, 'source_tree': tree, 'archive': archive.name,
              'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
              'classification': 'LOCAL_FIXTURE', 'deployed': False,
              'private_key_transferred': False}
    manifest = destination / 'release-manifest.json'
    manifest.write_text(json.dumps(result, indent=2) + '\n')
    os.chmod(manifest, 0o600)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', default='.')
    parser.add_argument('--sha', required=True)
    parser.add_argument('--expected-tree', required=True)
    parser.add_argument('--output-folder', required=True)
    args = parser.parse_args()
    print(json.dumps(package(args.repo, args.sha, args.expected_tree, args.output_folder), indent=2))
