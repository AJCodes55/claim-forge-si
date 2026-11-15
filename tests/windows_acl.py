"""Test-only native ACL inspection; do not substitute POSIX chmod bits on Windows."""

def read_security_sddl(path):
    import ctypes as c
    from ctypes import wintypes as w
    advapi=c.WinDLL('advapi32',use_last_error=True)
    kernel=c.WinDLL('kernel32',use_last_error=True)
    read=advapi.GetFileSecurityW
    read.argtypes=[w.LPCWSTR,w.DWORD,w.LPVOID,w.DWORD,c.POINTER(w.DWORD)];read.restype=w.BOOL
    convert=advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW
    convert.argtypes=[w.LPVOID,w.DWORD,w.DWORD,c.POINTER(w.LPWSTR),c.POINTER(w.DWORD)];convert.restype=w.BOOL
    free=kernel.LocalFree;free.argtypes=[w.HLOCAL];free.restype=w.HLOCAL
    needed=w.DWORD()
    read(str(path),5,None,0,c.byref(needed))  # OWNER + DACL
    if not needed.value:raise c.WinError(c.get_last_error())
    buffer=c.create_string_buffer(needed.value)
    if not read(str(path),5,buffer,needed,c.byref(needed)):raise c.WinError(c.get_last_error())
    text=w.LPWSTR()
    if not convert(buffer,1,5,c.byref(text),None):raise c.WinError(c.get_last_error())
    try:return text.value
    finally:free(c.cast(text,w.HLOCAL))


def assert_current_user_only(path):
    from adjudicator.ingestion.private_files import _current_user_sid
    sddl=read_security_sddl(path)
    sid=_current_user_sid()
    assert sddl.startswith(f'O:{sid}D:P')
    assert sddl.count('(A;')==1 and sddl.endswith(f';;;{sid})')
    assert ';;FA;;;' in sddl or ';OICI;FA;;;' in sddl
