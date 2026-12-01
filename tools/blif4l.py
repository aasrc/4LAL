"""blif4l.py -- reading a combinational BLIF and simulating it bit-parallel (make_mac.py and make_ti74181.py check their
output with it)."""


def parse_blif(path):
    """Combinational BLIF: (inputs, outputs, {signal: (fanins, cover rows)})."""
    with open(path) as f:
        t = f.read().replace('\r', '').replace('\\\n', ' ')
    ins, outs, defs, cur = [], [], {}, None
    for line in t.split('\n'):
        line = line.split('#')[0].strip()
        if not line:
            continue
        tok = line.split()
        if tok[0] == '.inputs':
            ins += tok[1:]
        elif tok[0] == '.outputs':
            outs += tok[1:]
        elif tok[0] == '.names':
            cur = (tok[1:-1], [])
            defs[tok[-1]] = cur
        elif tok[0] in ('.model', '.end'):
            pass
        elif tok[0].startswith('.'):
            raise ValueError('%s: unsupported %s' % (path, tok[0]))
        else:
            cur[1].append((tok[0], tok[1]) if cur[0] else ('', tok[0]))
    return ins, outs, defs


def simulate(blif, vec, width):
    ins, outs, defs = blif
    mask = (1 << width) - 1
    val = dict(vec)

    def ev(s):
        if s in val:
            return val[s]
        fanins, rows = defs[s]
        vs = [ev(x) for x in fanins]
        acc = 0
        for cube, _ in rows:
            term = mask
            for c, v in zip(cube, vs):
                if c == '1':
                    term &= v
                elif c == '0':
                    term &= ~v & mask
            acc |= term
        r = 0 if not rows else acc if rows[0][1] == '1' else ~acc & mask
        val[s] = r
        return r

    return [ev(o) for o in outs]
