"""Local packaging provenance/secret-boundary checks; no VDS or SSH access."""
import hashlib
import json
import subprocess
import tarfile

import pytest
import importlib.util
from pathlib import Path

spec=importlib.util.spec_from_file_location('test_vds_package',Path(__file__).resolve().parents[1]/'scripts/test-vds/package_release.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
package=module.package


def repository(tmp_path, private=False):
    repo=tmp_path/'repo';repo.mkdir()
    subprocess.run(['git','init','-q',str(repo)],check=True)
    subprocess.run(['git','-C',str(repo),'config','user.name','Synthetic fixture'],check=True)
    subprocess.run(['git','-C',str(repo),'config','user.email','fixture@example.invalid'],check=True)
    (repo/'app.txt').write_text('synthetic fixture source')
    if private:(repo/'.env').write_text('SYNTHETIC_NONCREDENTIAL_FIXTURE=1')
    subprocess.run(['git','-C',str(repo),'add','.'],check=True)
    subprocess.run(['git','-C',str(repo),'commit','-qm','fixture'],check=True)
    sha=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
    tree=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD^{tree}'],text=True).strip()
    return repo,sha,tree


def test_exact_archive_excludes_local_credentials_and_worktree_edits(tmp_path):
    repo,sha,tree=repository(tmp_path)
    (repo/'.env').write_text('SYNTHETIC_LOCAL_ONLY=1')
    (repo/'app.txt').write_text('uncommitted content must not be packaged')
    out=tmp_path/'artifact';result=package(repo,sha,tree,out)
    archive=out/result['archive']
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==result['archive_sha256']
    assert json.loads((out/'release-manifest.json').read_text())==result
    assert result['source_head']==sha and result['source_tree']==tree and not result['deployed']
    with tarfile.open(archive) as tar:
        assert '.env' not in tar.getnames() and '.git' not in tar.getnames()
        assert tar.extractfile('app.txt').read()==b'synthetic fixture source'
    with pytest.raises(ValueError,match='Destination must be new'):package(repo,sha,tree,out)


def test_package_rejects_unpinned_or_wrong_tree_before_writing(tmp_path):
    repo,sha,tree=repository(tmp_path)
    out=tmp_path/'artifact'
    with pytest.raises(ValueError,match='Exact full'):package(repo,'HEAD',tree,out)
    with pytest.raises(ValueError,match='TREE_MISMATCH'):package(repo,sha,'0'*40,out)
    assert not out.exists()


def test_package_rejects_tracked_private_paths_without_exposing_contents(tmp_path):
    repo,sha,tree=repository(tmp_path,private=True)
    out=tmp_path/'artifact'
    with pytest.raises(ValueError,match='PRIVATE_PATH_REFUSED: .env'):package(repo,sha,tree,out)
    assert not out.exists()


def test_inventory_stops_before_other_commands_on_wrong_executor(tmp_path):
    import os
    tools=tmp_path/'bin';tools.mkdir()
    for name,text in {'id':'printf fixture_user', 'hostname':'printf wrong_host', 'docker':'touch "$VDS_TEST_SENTINEL"'}.items():
        script=tools/name;script.write_text('#!/bin/sh\n'+text+'\n');script.chmod(0o700)
    sentinel=tmp_path/'must-not-exist'
    script=Path(__file__).resolve().parents[1]/'scripts/test-vds/read-only-inventory.sh'
    result=subprocess.run(['bash',str(script)],capture_output=True,text=True,
        env=os.environ|{'PATH':str(tools)+os.pathsep+os.environ['PATH'],'VDS_TEST_SENTINEL':str(sentinel)})
    assert result.returncode==78 and 'BLOCKED' in result.stderr and not sentinel.exists()
