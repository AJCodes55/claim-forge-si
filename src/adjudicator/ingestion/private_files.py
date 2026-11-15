"""Private, exclusive upload creation using the platform's actual file security model.

POSIX retains O_NOFOLLOW/0600. Windows creates a new file with an explicit protected
current-user ACL at creation; chmod's Unix-looking bits do not enforce Windows privacy.
"""
from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
import os
from pathlib import Path


def _reject_link(path: Path) -> None:
    # Resolve only after rejecting the configured root itself: resolving first would
    # hide a junction/symlink redirect. Parent configuration is trusted local input.
    if path.is_symlink() or path.is_junction():
        raise OSError('Upload directory must not be a symlink or junction')


def ensure_private_directory(path: Path) -> None:
    _reject_link(path)
    if os.name != 'nt':
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        api = _windows_api()
        with _security_attributes(inherit=True) as attributes:
            if not api['mkdir'](str(path.absolute()), api['ctypes'].byref(attributes)):
                error = api['ctypes'].get_last_error()
                if error != 183:  # an existing directory is allowed, not a redirected root
                    raise api['ctypes'].WinError(error)
    _reject_link(path)
    if not path.is_dir():
        raise NotADirectoryError('Upload root is not a directory')


def open_private_file(path: Path) -> int:
    """Return an owned descriptor for a newly created file, never overwrite/follow one."""
    if os.name == 'nt':
        return _open_windows_file(path)
    if not hasattr(os, 'O_NOFOLLOW'):
        raise OSError('This platform cannot enforce no-follow upload creation')
    return os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                   | getattr(os, 'O_CLOEXEC', 0), 0o600)


@lru_cache(maxsize=1)
def _windows_api():
    # Imported lazily so POSIX can import/use the module without any Windows APIs.
    import ctypes
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    advapi = ctypes.WinDLL('advapi32', use_last_error=True)

    class SecurityAttributes(ctypes.Structure):
        _fields_ = [('nLength', w.DWORD), ('lpSecurityDescriptor', w.LPVOID), ('bInheritHandle', w.BOOL)]

    definitions = {
        'process': (kernel.GetCurrentProcess, [], w.HANDLE),
        'close': (kernel.CloseHandle, [w.HANDLE], w.BOOL),
        'free': (kernel.LocalFree, [w.HLOCAL], w.HLOCAL),
        'token': (advapi.OpenProcessToken, [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)], w.BOOL),
        'token_info': (advapi.GetTokenInformation, [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD)], w.BOOL),
        'sid_text': (advapi.ConvertSidToStringSidW, [w.LPVOID, ctypes.POINTER(w.LPWSTR)], w.BOOL),
        'descriptor': (advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW,
                       [w.LPCWSTR, w.DWORD, ctypes.POINTER(w.LPVOID), ctypes.POINTER(w.DWORD)], w.BOOL),
        'create': (kernel.CreateFileW, [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.POINTER(SecurityAttributes),
                                      w.DWORD, w.DWORD, w.HANDLE], w.HANDLE),
        'mkdir': (kernel.CreateDirectoryW, [w.LPCWSTR, ctypes.POINTER(SecurityAttributes)], w.BOOL),
    }
    api = {'ctypes':ctypes, 'w':w, 'attributes':SecurityAttributes}
    for name,(function,arguments,result) in definitions.items():
        function.argtypes=arguments
        function.restype=result
        api[name]=function
    return api


def _current_user_sid() -> str:
    api=_windows_api();c=api['ctypes'];w=api['w'];token=w.HANDLE()
    if not api['token'](api['process'](),0x0008,c.byref(token)):  # TOKEN_QUERY
        raise c.WinError(c.get_last_error())
    try:
        needed=w.DWORD()
        api['token_info'](token,1,None,0,c.byref(needed))  # TokenUser, discover buffer size
        if not needed.value:
            raise c.WinError(c.get_last_error())
        buffer=c.create_string_buffer(needed.value)
        if not api['token_info'](token,1,buffer,needed,c.byref(needed)):
            raise c.WinError(c.get_last_error())
        sid=c.cast(buffer,c.POINTER(w.LPVOID))[0]  # TOKEN_USER begins with SID_AND_ATTRIBUTES.Sid
        text=w.LPWSTR()
        if not api['sid_text'](sid,c.byref(text)):
            raise c.WinError(c.get_last_error())
        try:return text.value
        finally:api['free'](c.cast(text,w.HLOCAL))
    finally:
        api['close'](token)


@contextmanager
def _security_attributes(*, inherit=False):
    api=_windows_api();c=api['ctypes'];w=api['w'];descriptor=w.LPVOID()
    sid=_current_user_sid()
    flags='OICI' if inherit else ''
    # Set owner explicitly and protect the DACL from inherited broad permissions.
    # Failure to construct/apply this ACL aborts creation; no chmod/raw-open fallback.
    sddl=f'O:{sid}D:P(A;{flags};FA;;;{sid})'
    if not api['descriptor'](sddl,1,c.byref(descriptor),None):
        raise c.WinError(c.get_last_error())
    try:
        yield api['attributes'](c.sizeof(api['attributes']),descriptor,False)
    finally:
        api['free'](descriptor)


def _open_windows_file(path: Path) -> int:
    import msvcrt
    api=_windows_api();c=api['ctypes']
    with _security_attributes() as attributes:
        handle=api['create'](str(path.absolute()),0x40000000,0,c.byref(attributes),1,
                             0x80 | 0x00200000,None)  # GENERIC_WRITE; CREATE_NEW; OPEN_REPARSE_POINT
        error=c.get_last_error()
    if handle==c.c_void_p(-1).value:
        raise c.WinError(error)
    try:
        # Ownership transfers to the CRT descriptor only on success; avoid handle leaks.
        fd=msvcrt.open_osfhandle(handle,os.O_WRONLY | os.O_BINARY)
    except BaseException:
        api['close'](handle)
        raise
    try:
        os.set_inheritable(fd,False)
    except BaseException:
        os.close(fd)
        raise
    return fd
