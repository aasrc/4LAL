"""gate_types.py -- how many gate types one bolt-on can be, as a function of the series limit s (the README's table).

A t-gate network from the clock to y conducts when some clock-to-y path has all its switches on, so it computes an OR of
path products; with at most s switches on any path, each product has at most s literals. Conversely, any OR of products of
at most s literals is built as parallel chains. A bolt-on needs that both for y (f) and for not y (not f): f must be an OR of
products of at most s literals and an AND of clauses of at most s literals (s-DNF and s-CNF).

Gate types are NPN classes: functions that differ only by input order, input inversion or output inversion count once,
since those are wiring in 4LAL. Up to four inputs the classes are found by enumeration (seconds). Five inputs (--n 5) use
Burnside's lemma over the conjugacy classes of the signed-permutation group, with numpy; they take hours (about 20 minutes,
1 hour and 2.5 hours for s = 4, 3, 2 on a 10-core desktop). The two methods agree at four inputs (--check).

    python synth/gate_types.py              # the table for up to 4 inputs
    python synth/gate_types.py --n 5        # adds 5 inputs (hours; needs numpy)
    python synth/gate_types.py --check      # Burnside against enumeration at 4 inputs (needs numpy)
"""
import argparse
import itertools


# ---- enumeration (n <= 4) -------------------------------------------------------------------------------------------

def cubes(n, s):
    """bitmasks (over the 2^n points) of every subcube that fixes at most s variables"""
    out = []
    for k in range(s + 1):
        for vs in itertools.combinations(range(n), k):
            for vals in itertools.product((0, 1), repeat=k):
                m = 0
                for x in range(1 << n):
                    if all(((x >> v) & 1) == b for v, b in zip(vs, vals)):
                        m |= 1 << x
                out.append(m)
    return out


def width_ok(f, cs):
    """f is the OR of the cubes in cs that lie inside f"""
    cover = 0
    for c in cs:
        if f & c == c:
            cover |= c
    return cover == f


def point_maps(n):
    """for each input permutation and inversion: the map of points x -> g(x)"""
    maps = []
    for perm in itertools.permutations(range(n)):
        for neg in range(1 << n):
            maps.append([sum(((x >> i) & 1) << perm[i] for i in range(n)) ^ neg for x in range(1 << n)])
    return maps


def classes_enum(n, s):
    """number of NPN classes of n-input functions that fit series limit s"""
    full = (1 << (1 << n)) - 1
    cs = cubes(n, s)
    maps = point_maps(n)
    seen, count = set(), 0
    for f in range(full + 1):
        if f in seen:
            continue
        for mp in maps:
            g = sum(1 << y for x, y in enumerate(mp) if (f >> x) & 1)
            seen.add(g)
            seen.add(full ^ g)
        if width_ok(f, cs) and width_ok(full ^ f, cs):
            count += 1
    return count


# ---- Burnside's lemma (n = 5), vectorized ---------------------------------------------------------------------------

def classes_burnside(n, s, report=None):
    """(NPN classes, functions) of n-input functions that fit series limit s. Property P_s, with d = n - s: every point of f
    lies on a d-dimensional face of the cube inside f, and the same for not f. P_s is invariant under the NPN group G, so
    #classes = (1/|G|) * sum over g of #{f in P_s : g f = f}, one term per conjugacy class (the signed cycle type)."""
    import numpy as np
    NP = 1 << n
    mask0 = [sum(1 << x for x in range(NP) if not (x >> i) & 1) for i in range(n)]
    U = np.uint32 if NP == 32 else np.uint64
    full = U((1 << NP) - 1)

    def flip(f, i):
        sh, m = U(1 << i), U(mask0[i])
        return ((f & m) << sh) | ((f >> sh) & m)

    def covered(f, d):
        if d == 0:
            return f
        cov = np.zeros_like(f)
        for D in itertools.combinations(range(n), d):
            inside = f.copy()
            for k in range(1, d + 1):
                for T in itertools.combinations(D, k):
                    g = f
                    for i in T:
                        g = flip(g, i)
                    inside &= g
            cov |= inside
        return cov

    def prop(f):
        d = n - s
        nf = (~f) & full
        return (covered(f, d) == f) & (covered(nf, d) == nf)

    def cycles(mp):
        seen, out = set(), []
        for x in range(NP):
            if x not in seen:
                c, y = [], x
                while y not in seen:
                    seen.add(y)
                    c.append(y)
                    y = mp[y]
                out.append(c)
        return out

    def fixed(mp, outneg, chunk=1 << 24):
        cyc = cycles(mp)
        if outneg and any(len(c) % 2 for c in cyc):
            return 0
        if s >= n:                                            # every function fits: count the fixed functions directly
            return 1 << len(cyc)
        masks = []
        for c in cyc:                                         # outneg: f alternates along each cycle
            if outneg:
                masks.append((sum(1 << c[k] for k in range(0, len(c), 2)), sum(1 << c[k] for k in range(1, len(c), 2))))
            else:
                masks.append((sum(1 << x for x in c), 0))
        total = 0
        for start in range(0, 1 << len(masks), chunk):
            idx = np.arange(start, min(1 << len(masks), start + chunk), dtype=np.uint64)
            f = np.zeros(idx.shape, dtype=U)
            for j, (a, b) in enumerate(masks):
                bit = ((idx >> np.uint64(j)) & np.uint64(1)).astype(bool)
                f |= np.where(bit, U(a), U(b))
            total += int(prop(f).sum())
        return total

    reps = {}
    for perm in itertools.permutations(range(n)):
        for neg in range(1 << n):
            seen, sig = set(), []
            for i in range(n):
                if i not in seen:
                    L, par, j = 0, 0, i
                    while j not in seen:
                        seen.add(j)
                        par ^= (neg >> j) & 1
                        j = perm[j]
                        L += 1
                    sig.append((L, par))
            sig = tuple(sorted(sig))
            if sig not in reps:
                reps[sig] = [perm, neg, 0]
            reps[sig][2] += 1
    order = 2 * sum(r[2] for r in reps.values())
    tot, nfun = 0, None
    for sig, (perm, neg, size) in reps.items():
        mp = [sum(((x >> i) & 1) << perm[i] for i in range(n)) ^ neg for x in range(NP)]
        for outneg in (False, True):
            k = fixed(mp, outneg)
            if sig == tuple((1, 0) for _ in range(n)) and not outneg:
                nfun = k                                      # the identity fixes every function that fits
            tot += size * k
    assert tot % order == 0
    return tot // order, nfun


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--n', type=int, default=4, choices=[2, 3, 4, 5], help='largest number of inputs (5 takes hours)')
    ap.add_argument('--check', action='store_true', help='Burnside against enumeration at 4 inputs')
    a = ap.parse_args()
    if a.check:
        for s in range(1, 5):
            e, (b, _) = classes_enum(4, s), classes_burnside(4, s)
            print(f'4 inputs, s={s}: enumeration {e}, Burnside {b}: {"agree" if e == b else "DISAGREE"}')
        return
    ns = list(range(2, a.n + 1))
    print('gate types (NPN classes) of functions of up to n inputs, by series limit s')
    print('s   ' + ''.join(f'{"n=" + str(n):>10}' for n in ns))
    for s in range(1, a.n + 1):
        row = []
        for n in ns:
            c = classes_enum(n, min(s, n)) if n <= 4 else classes_burnside(n, s)[0]
            row.append(c)
        print(f'{s:<4}' + ''.join(f'{c:>10,}' for c in row), flush=True)


if __name__ == '__main__':
    main()
