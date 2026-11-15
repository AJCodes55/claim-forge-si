"""Real filesystem checks for exclusive creation and native Windows/POSIX privacy."""
import io
import os
from types import SimpleNamespace

import pytest
from pdf_factory import INVOICE_LINES, make_pdf

from adjudicator.ingestion.private_files import ensure_private_directory, open_private_file
from adjudicator.ingestion.pdf import store_upload, artifact_path
from adjudicator.ingestion.errors import NotFound
from adjudicator.storage.db import connect


def test_private_file_is_exclusive_noninheritable_and_uses_native_permissions(tmp_path):
    root=tmp_path/'uploads';ensure_private_directory(root)
    path=root/'new.part';fd=open_private_file(path)
    try:
        assert not os.get_inheritable(fd)
        os.write(fd,b'private payload')
    finally:os.close(fd)
    assert path.read_bytes()==b'private payload'
    with pytest.raises(FileExistsError):open_private_file(path)
    assert path.read_bytes()==b'private payload'
    if os.name=='nt':
        from windows_acl import assert_current_user_only
        assert_current_user_only(root)
        assert_current_user_only(path)
    else:
        assert path.stat().st_mode & 0o777==0o600


def test_exclusive_create_collision_never_deletes_existing_file(tmp_path,monkeypatch):
    conn=connect(tmp_path/'cases.db');root=tmp_path/'uploads';ensure_private_directory(root)
    fake_id='a'*32;existing=root/f'art_{fake_id}.part';existing.write_bytes(b'existing private file')
    monkeypatch.setattr('adjudicator.ingestion.pdf.uuid.uuid4',lambda:SimpleNamespace(hex=fake_id))
    with pytest.raises(FileExistsError):store_upload(conn,root,'CASE-COLLISION',io.BytesIO(make_pdf([(INVOICE_LINES,False)])),100000)
    assert existing.read_bytes()==b'existing private file'
    assert conn.execute('SELECT count(*) FROM artifacts').fetchone()[0]==0
    conn.close()


def test_symlink_root_is_rejected(tmp_path):
    outside=tmp_path/'outside';outside.mkdir();root=tmp_path/'uploads'
    from link_helpers import directory_link
    directory_link(root,outside)
    with pytest.raises(OSError):ensure_private_directory(root)
    assert list(outside.iterdir())==[]


def test_symlink_candidate_is_not_followed_or_deleted(tmp_path):
    root=tmp_path/'uploads';ensure_private_directory(root)
    outside=tmp_path/'outside';outside.write_bytes(b'preserve')
    link=root/'candidate.part'
    from link_helpers import file_link
    file_link(link,outside)
    with pytest.raises(OSError):open_private_file(link)
    assert link.is_symlink() and outside.read_bytes()==b'preserve'


@pytest.mark.skipif(os.name!='nt',reason='Native Windows file security branch')
def test_windows_creation_does_not_require_a_posix_nofollow_constant(tmp_path,monkeypatch):
    monkeypatch.delattr(os,'O_NOFOLLOW',raising=False)
    root=tmp_path/'uploads';ensure_private_directory(root)
    fd=open_private_file(root/'new.part');os.close(fd)
    from windows_acl import assert_current_user_only
    assert_current_user_only(root/'new.part')


@pytest.mark.skipif(os.name!='nt',reason='Native Windows ACL failure')
def test_acl_setup_failure_creates_no_file(tmp_path,monkeypatch):
    from adjudicator.ingestion import private_files
    root=tmp_path/'uploads';ensure_private_directory(root)
    def failed():raise OSError('simulated ACL failure')
    monkeypatch.setattr(private_files,'_current_user_sid',failed)
    with pytest.raises(OSError):open_private_file(root/'new.part')
    assert list(root.iterdir())==[]
