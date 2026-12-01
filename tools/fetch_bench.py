"""fetch_bench.py -- download the 20 Zulehner-19 benchmarks, and c880, into benchmarks/blif/ and check them against
tools/SHA256SUMS.

The BLIFs are not kept in the repository (they are public archival data). They come from P. Fiser's benchmark
collection, https://ddd.fit.cvut.cz/www/prj/Benchmarks/:
    IWLS93.7z  blif/<name>.blif   apex5 apex6 des ex4p frg2 i2 i3 i4 i5 i6 i7 i8 i10 o64 pair rot x3
    ISCAS.7z   blif/<name>.blif   c2670 c5315 c7552
Not in Zulehner-19:
    ISCAS.7z   blif/c880.blif   c880 (ISCAS-85 8-bit ALU; 60 inputs, 26 outputs; 306 AIG ANDs, about 1/4.5 of c5315)
    ti74181 (the TI 74181 4-bit ALU; 72 AIG ANDs) is in no archive: make_ti74181.py builds it from the ISCAS
    high-level models; make_mac.py builds mac<N>.
Each file is extracted byte for byte; a checksum mismatch is reported and the file is kept for
inspection.

Needs py7zr (pip install py7zr).
usage: python tools/fetch_bench.py
"""
import hashlib
import os
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import BLIF  # noqa: E402
BASE = 'https://ddd.fit.cvut.cz/www/prj/Benchmarks/'
WANT = {                                    # archive: (folder in the archive, names)
    'IWLS93.7z': ('blif/', 'apex5 apex6 des ex4p frg2 i2 i3 i4 i5 i6 i7 i8 i10 o64 pair rot x3'.split()),
    'ISCAS.7z': ('blif/', 'c2670 c5315 c7552 c880'.split()),
}


def main():
    import py7zr
    bench = BLIF
    os.makedirs(bench, exist_ok=True)
    sums = {}
    with open(os.path.join(HERE, 'SHA256SUMS')) as f:
        for line in f:
            h, name = line.split()
            sums[name] = h
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for archive, (folder, names) in WANT.items():
            path = os.path.join(tmp, archive)
            print('downloading', BASE + archive)
            urllib.request.urlretrieve(BASE + archive, path)
            targets = [folder + '%s.blif' % n for n in names]
            with py7zr.SevenZipFile(path) as z:
                z.extract(path=tmp, targets=targets)
            for n in names:
                with open(os.path.join(tmp, folder, n + '.blif'), 'rb') as f:
                    data = f.read()
                with open(os.path.join(bench, n + '.blif'), 'wb') as f:
                    f.write(data)
                ok = hashlib.sha256(data).hexdigest() == sums[n + '.blif']
                bad += not ok
                print('  %-6s %s' % (n, 'ok' if ok else 'CHECKSUM MISMATCH'))
    n = sum(len(names) for _, names in WANT.values())
    print('%d of %d files match SHA256SUMS' % (n - bad, n))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
