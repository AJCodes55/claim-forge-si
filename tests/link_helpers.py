"""Use actual filesystem links where the current OS/account permits creating them."""
import os
import subprocess
import pytest


def directory_link(link,target):
    if os.name=='nt':
        # Directory junctions exercise redirected-root handling without requiring
        # Windows' separate symbolic-link creation privilege.
        subprocess.run(['cmd.exe','/c','mklink','/J',str(link),str(target)],check=True,capture_output=True)
    else:
        link.symlink_to(target,target_is_directory=True)


def file_link(link,target):
    try:link.symlink_to(target)
    except OSError as exc:
        if os.name=='nt' and exc.winerror==1314:
            pytest.skip('Windows account lacks symbolic-link creation privilege; traversal, junction and exclusive-file checks still run')
        raise
