# Various functions to expose components version

import ctypes
import re


def read_distinfo():  # pragma: nocover
    with open("/etc/os-release") as fo:
        distinfos = parse_lsb_release(fo)
    return distinfos


def parse_lsb_release(lines):
    _assignement_re = re.compile(r"""(?P<variable>[A-Z_]+)="(?P<value>[^"]+)"$""")
    infos = dict()
    for line in lines:
        m = _assignement_re.match(line)
        if not m:
            continue
        infos[m.group("variable")] = m.group("value")
    return infos


def load_libpq():
    """Load and return the libpq library using ctypes."""
    # Try to find libpq using ctypes.util.find_library
    libpq_path = ctypes.util.find_library('pq')
    
    if libpq_path is None:
        raise ImportError("Could not find libpq library")
    
    libpq = ctypes.CDLL(libpq_path)
    
    # Define the return type and argument types for PQlibVersion
    # PQlibVersion returns an int (the version number) and takes no arguments
    libpq.PQlibVersion.restype = ctypes.c_int
    libpq.PQlibVersion.argtypes = []
    
    return libpq


def read_libpq_version():
    # Search libpq version bound to this process.

    try:
        # For psycopg2 2.7+
        from psycopg2.extensions import libpq_version

        return libpq_version()
    except ImportError:
        libpq = load_libpq()
        return libpq.PQlibVersion()


def format_pq_version(version):
    pqnums = [version / 10000, version % 100]
    if version <= 100000:
        pqnums[1:1] = [(version % 10000) / 100]
    return ".".join(str(int(n)) for n in pqnums)
