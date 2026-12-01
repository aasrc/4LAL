"""Minimal AIGER reader (binary 'aig' and ASCII 'aag'), combinational only.

An AIG is returned as a plain object:
  ni, no         number of primary inputs and outputs
  ands           list of (lhs, rhs0, rhs1) literals, in file order (topological)
  outputs        list of output literals
Literals follow AIGER: var*2 + complement bit; var 0 is constant false, vars
1..ni are the inputs, ni+1.. are the AND nodes.
"""


class AIG:
    def __init__(self, ni, outputs, ands, name=''):
        self.ni = ni
        self.no = len(outputs)
        self.outputs = outputs
        self.ands = ands
        self.name = name

    @property
    def na(self):
        return len(self.ands)


def _decode(data, pos):
    x = 0
    i = 0
    while True:
        ch = data[pos]
        pos += 1
        x |= (ch & 0x7f) << (7 * i)
        i += 1
        if not ch & 0x80:
            return x, pos


def read(path):
    with open(path, 'rb') as f:
        data = f.read()
    nl = data.index(b'\n')
    hdr = data[:nl].split()
    fmt = hdr[0].decode()
    m, i, l, o, a = (int(x) for x in hdr[1:6])
    if l:
        raise ValueError('%s: %d latches; only combinational AIGs are handled' % (path, l))
    if fmt == 'aag':
        lines = data.decode().splitlines()[1:]
        outputs = [int(lines[i + k]) for k in range(o)]
        ands = [tuple(int(t) for t in lines[i + o + k].split()) for k in range(a)]
        return AIG(i, outputs, ands, path)
    if fmt != 'aig':
        raise ValueError('%s: not an AIGER file' % path)
    pos = nl + 1
    outputs = []
    for _ in range(o):
        e = data.index(b'\n', pos)
        outputs.append(int(data[pos:e]))
        pos = e + 1
    ands = []
    for k in range(a):
        lhs = 2 * (i + 1 + k)
        d0, pos = _decode(data, pos)
        d1, pos = _decode(data, pos)
        r0 = lhs - d0
        r1 = r0 - d1
        ands.append((lhs, r0, r1))
    return AIG(i, outputs, ands, path)


def write_aag(aig, path):
    with open(path, 'w', newline='\n') as f:
        f.write('aag %d %d 0 %d %d\n' % (aig.ni + aig.na, aig.ni, aig.no, aig.na))
        for k in range(aig.ni):
            f.write('%d\n' % (2 * (k + 1)))
        for lit in aig.outputs:
            f.write('%d\n' % lit)
        for lhs, r0, r1 in aig.ands:
            f.write('%d %d %d\n' % (lhs, r0, r1))
