"""gen4l.py -- write the 4LAL cell library lib/4L.cir and its unit-test benches lib/UT_4L_*.cir.

    python lib/gen4l.py

4LAL is quad-rail 2LAL. A signal x is four wires: xT xC (the value, a 2LAL dual-rail pair) and nxT nxC (its negation). Every cell is one phase
wide (inputs on L0's phase, outputs on L1's), in Frank's form unless it says otherwise. A bench is a ring of 4-phase columns; each column holds
some lanes (4LAL signals) from node 0 to node 4, with cells at phases 0-3, and buffers wherever a lane has no cell. The bench writes the .ic: the
word a column held at cycle -1, mid-flight on nodes 2 and 3 (the phases whose clocks are high at t = 0), everything else at rest. Each check
reads some signals at some nodes every 2LAL cycle (4 ticks; node k is on clock Pk, high at ticks k+1 to k+2 of the cycle) as the sign of T - C,
compares outputs with their expected functions and every negation rail with its value rail, and writes CSV rows.
The decks are CRLF.
"""
import itertools
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LIBDIR = HERE                                   # lib/: 4L.cir and its benches are written beside this script
CLK = ['L0 L1 L2 L3', 'L1 L2 L3 L0', 'L2 L3 L0 L1', 'L3 L0 L1 L2']
RENAMED = 'L1 L0 L3 L2'


def write(name, text):
    with open(os.path.join(LIBDIR, name), 'w', newline='') as f:
        f.write(text.strip('\n').replace('\n', '\r\n') + '\r\n')


def sig4(base):
    """The four port names of a cell signal: base T, base C, its negation T and C."""
    return f'{base}T {base}C n{base}T n{base}C'


class Net:
    """PASS lines for a subcircuit body: p(drain, gate signal, source); the gate signal 'bi' means biT/biC, 'nbi' its negation."""
    def __init__(self):
        self.lines, self.n = [], 0

    def p(self, d, g, s, note=''):
        self.n += 1
        self.lines.append(f'XP{self.n} {d} {g}T {g}C {s} nsub psub PASS mw={{mw}}' + (f'   $ {note}' if note else ''))

    def add(self, line):
        self.lines.append(line)

    def text(self):
        return '\n'.join(self.lines)


def cell_and_or(kind):
    """ANDC / ORC: (a, b) -> (a, b, y). a and b are carried; y is a new line, so this cell has no reverse t-gates for it.
    AND: yT <- aoT [bi] (a's carried copy, gated by b), nyT <- L1 [nai] + L1 [nbi]. OR: the rails exchanged."""
    n = Net()
    for x in ('a', 'b'):
        n.add(f'X{x} {x}iT {x}iC {x}oT {x}oC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}')
        n.add(f'Xn{x} n{x}iT n{x}iC n{x}oT n{x}oC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}')
    pos, neg = ('', 'n') if kind == 'AND' else ('n', '')
    # the product rail: from a's carried copy (pos or neg rail), gated by b's same rail
    for r, src in (('T', f'{pos}aoT'), ('C', f'{pos}aoC')):
        n.p(f'{pos}yo{r}', f'{pos}bi', src)
    # the sum rail: from the clock, one t-gate per input
    for r, clk in (('T', 'L1'), ('C', 'L3')):
        n.p(f'{neg}yo{r}', f'{neg}ai', clk)
        n.p(f'{neg}yo{r}', f'{neg}bi', clk)
    return n.text()


def rst_fet(wire, high):
    """A reset transistor (rst=1): ties a wire to the DC rail it starts at, while rst is high (rstn low)."""
    return (f'xRS{wire} {wire} rstn psub psub pFET n=1 m=1' if high else f'xRS{wire} {wire} rst nsub nsub nFET n=1 m=1')


def rst_guard(ic_text, fets):
    """The .ic, or with rst=1 reset transistors in its place (the simple reset: each starting value a transistor to its rail)."""
    return '\n'.join(['.if (rst == 0)', ic_text, '.else'] + fets + ['.endif'])


def lib():
    andc, orc = cell_and_or('AND'), cell_and_or('OR')
    # gate only: y = a.b, a and b read and carried by others (buffers); y's product rail from a's buffered copy (ac)
    andg = Net()
    for r in ('T', 'C'):
        andg.p(f'yo{r}', 'br', f'ac{r}', "y = a.b: a's buffered copy, gated by b" if r == 'T' else '')
    for r, clk in (('T', 'L1'), ('C', 'L3')):
        andg.p(f'nyo{r}', 'nar', clk, 'not y = -a + -b, from the clock' if r == 'T' else '')
        andg.p(f'nyo{r}', 'nbr', clk)
    # Zulehner-19's element as drawn (Fig. 2b AND in series from the clock): y's product rail through two t-gates in series,
    # the middle node m its own, with no path back to rest (the Y2 = A of their Example 1 is not in their count)
    andz = Net()
    for r, clk in (('T', 'L1'), ('C', 'L3')):
        andz.p(f'm{r}', 'ar', clk, 'y = a.b: the clock through a, then b (series; m is an internal node)' if r == 'T' else '')
        andz.p(f'yo{r}', 'br', f'm{r}')
    for r, clk in (('T', 'L1'), ('C', 'L3')):
        andz.p(f'nyo{r}', 'nar', clk, 'not y = -a + -b, from the clock' if r == 'T' else '')
        andz.p(f'nyo{r}', 'nbr', clk)
    # half adder: L4_CNOT (a -> b) plus the carry line, as ANDC's y
    ha = Net()
    ha.add('X0 aiT aiC naiT naiC biT biC nbiT nbiC aoT aoC naoT naoC soT soC nsoT nsoC L0 L1 L2 L3 nsub psub L4_CNOT mw={mw}')
    for r, src in (('T', 'aoT'), ('C', 'aoC')):
        ha.p(f'co{r}', 'bi', src, 'carry = a.b, from a\'s carried copy' if r == 'T' else '')
    for r, clk in (('T', 'L1'), ('C', 'L3')):
        ha.p(f'nco{r}', 'nai', clk, 'not carry = -a + -b, from the clock' if r == 'T' else '')
        ha.p(f'nco{r}', 'nbi', clk)
    # one-phase Peres with setters and retractors
    pe = Net()
    pe.add('X0 aiT aiC naiT naiC biT biC nbiT nbiC aoT aoC naoT naoC boT boC nboT nboC L0 L1 L2 L3 nsub psub L4_CNOT mw={mw}   $ a, and b ^= a')
    for r, clk, src in (('T', 'L1', 'aoT'), ('C', 'L3', 'aoC')):
        pe.p(f'p{r}', 'nai', clk, f'forward {r} rails: pass node p{r} (charged iff a.b = 0)')
        pe.p(f'p{r}', 'nbi', clk)
        pe.p(f'f{r}', 'bi', src, f'flip node f{r} (charged iff a.b = 1), from a\'s carried copy')
        pe.p(f'co{r}', 'ci', f'p{r}')
        pe.p(f'co{r}', 'nci', f'f{r}')
        pe.p(f'nco{r}', 'nci', f'p{r}')
        pe.p(f'nco{r}', 'ci', f'f{r}')
        pe.p(f'p{r}', 'naq', clk, 'retractors, gated by a and b\' two phases after the inputs: a.b = 0 iff -a + b\'')
        pe.p(f'p{r}', 'bq', clk)
        pe.p(f'f{r}', 'nbq', src, 'a.b = 1 iff a.-b\': back to rest with a\'s carried copy')
    for r, clk, src in (('T', 'L0', 'aiT'), ('C', 'L2', 'aiC')):
        pe.p(f'rp{r}', 'nao', clk, f'reverse {r} rails: c = c\' XOR a.b, a.b in output terms is a.-b\'')
        pe.p(f'rp{r}', 'bo', clk)
        pe.p(f'rf{r}', 'nbo', src)
        pe.p(f'ci{r}', 'co', f'rp{r}')
        pe.p(f'ci{r}', 'nco', f'rf{r}')
        pe.p(f'nci{r}', 'nco', f'rp{r}')
        pe.p(f'nci{r}', 'co', f'rf{r}')
        pe.p(f'rp{r}', 'nap', clk, 'setters, gated by a and b one phase before the inputs')
        pe.p(f'rp{r}', 'nbp', clk)
        pe.p(f'rf{r}', 'bp', src)
    for k, r in enumerate(('ciT', 'ciC', 'nciT', 'nciC')):
        pe.add(f'C{k} {r} nsub 4f')
    # OR3 with copy: y = a + b + c. Sum rail from the clock; the product rail -a.-b.-c needs one internal node x (charged iff -a.-b, from a's
    # negation copy through nb), retracted to that copy through nb two phases on (b must be held one phase).
    o3 = Net()
    for x in ('a', 'b', 'c'):
        o3.add(f'X{x} {x}iT {x}iC {x}oT {x}oC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}')
        o3.add(f'Xn{x} n{x}iT n{x}iC n{x}oT n{x}oC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}')
    for r, clk, src in (('T', 'L1', 'naoT'), ('C', 'L3', 'naoC')):
        for x in ('a', 'b', 'c'):
            o3.p(f'yo{r}', f'{x}i', clk, f'{r} rails: sum from the clock' if x == 'a' else '')
        o3.p(f'x{r}', 'nbi', src, 'internal node x: -a.-b, from a\'s negation copy')
        o3.p(f'nyo{r}', 'nci', f'x{r}')
        o3.p(f'x{r}', 'nbq', src, 'retractor: x back to rest with that copy, gated by b two phases on')
    # Fredkin: (c, x, y) -> (c, x', y'), x' = c ? y : x. Private copies of x and y (one t-gate from the clock each, charged iff the input is 1)
    # are steered by c to the outputs; retractors keep each copy joined to its output, gated by c two phases on, so it falls with that output.
    # The reverse network is the mirror: private copies of x' and y' on L0, steered back to the inputs, with setters gated by c one phase before.
    fr = Net()
    fr.add('Xc ciT ciC coT coC L0 L1 L2 L3 nsub psub PHAS2 mw={mw}      $ control: carried')
    fr.add('Xnc nciT nciC ncoT ncoC L0 L1 L2 L3 nsub psub PHAS2 mw={mw}')
    for r, clk in (('T', 'L1'), ('C', 'L3')):
        for v in ('x', 'nx', 'y', 'ny'):
            fr.p(f'q{v}{r}', f'{v}i', clk, f'forward {r} rails: private copies of the inputs' if v == 'x' else '')
        for o, (straight, crossed) in (('xo', ('qx', 'qy')), ('nxo', ('qnx', 'qny')), ('yo', ('qy', 'qx')), ('nyo', ('qny', 'qnx'))):
            fr.p(f'{o}{r}', 'nci', f'{straight}{r}')
            fr.p(f'{o}{r}', 'ci', f'{crossed}{r}')
            fr.p(f'{straight}{r}', 'ncq', f'{o}{r}', 'retractors: the same joins, gated by c two phases on' if o == 'xo' else '')
            fr.p(f'{crossed}{r}', 'cq', f'{o}{r}')
    for r, clk in (('T', 'L0'), ('C', 'L2')):
        for v in ('x', 'nx', 'y', 'ny'):
            fr.p(f'r{v}{r}', f'{v}o', clk, f'reverse {r} rails: private copies of the outputs' if v == 'x' else '')
        for i, (straight, crossed) in (('xi', ('rx', 'ry')), ('nxi', ('rnx', 'rny')), ('yi', ('ry', 'rx')), ('nyi', ('rny', 'rnx'))):
            fr.p(f'{i}{r}', 'nco', f'{straight}{r}')
            fr.p(f'{i}{r}', 'co', f'{crossed}{r}')
            fr.p(f'{straight}{r}', 'ncp', f'{i}{r}', 'setters: the same joins, gated by c one phase before' if i == 'xi' else '')
            fr.p(f'{crossed}{r}', 'cp', f'{i}{r}')
    for k, r in enumerate(('xiT', 'xiC', 'nxiT', 'nxiC', 'yiT', 'yiC', 'nyiT', 'nyiC')):
        fr.add(f'C{k} {r} nsub 4f')
    def ic(node, act, cond):
        """.ic of an internal node pair (node T, node C): at rest unless the cell's forward (icf) or reverse (icr) nodes are holding a
        word at t = 0, and then charged iff cond (in the cell's 0/1 value parameters). The bench sets icf, icr and the values."""
        return (f'V({node}T)={{gg+(vv-gg)*{act}*({cond})}} '
                f'V({node}C)={{vv-(vv-gg)*{act}*({cond})}}')
    xp, yp = 'vc*vy+(1-vc)*vx', 'vc*vx+(1-vc)*vy'
    fr_ic = '\n.ic '.join(' '.join(ic(f'{pre}{v}', act, c) for v, c in cs) for pre, act, cs in (
        ('q', 'icf', (('x', 'vx'), ('nx', '1-vx'), ('y', 'vy'), ('ny', '1-vy'))),
        ('r', 'icr', (('x', xp), ('nx', f'1-({xp})'), ('y', yp), ('ny', f'1-({yp})')))))
    pe_ic = ' '.join([ic('p', 'icf', '1-va*vb'), ic('f', 'icf', 'va*vb')]) + '\n.ic ' + ' '.join([ic('rp', 'icr', '1-va*vb'), ic('rf', 'icr', 'va*vb')])
    o3_ic = ic('x', 'icf', '(1-va)*(1-vb)')

    def rst_int(pairs):
        """Reset transistors for internal node pairs (node, act, cond): T to Vp and C to GND when charged, else the reverse."""
        out = []
        for node, act, cond in pairs:
            out += [f'.if ({act}*({cond}) > 0.5)', rst_fet(f'{node}T', True), rst_fet(f'{node}C', False), '.else',
                    rst_fet(f'{node}T', False), rst_fet(f'{node}C', True), '.endif']
        return out
    pe_rst = rst_guard('.ic ' + pe_ic, rst_int([('p', 'icf', '1-va*vb'), ('f', 'icf', 'va*vb'), ('rp', 'icr', '1-va*vb'),
                                               ('rf', 'icr', 'va*vb')]))
    o3_rst = rst_guard('.ic ' + o3_ic, rst_int([('x', 'icf', '(1-va)*(1-vb)')]))
    fr_rst = rst_guard('.ic ' + fr_ic, rst_int(
        [(f'q{v}', 'icf', c) for v, c in (('x', 'vx'), ('nx', '1-vx'), ('y', 'vy'), ('ny', '1-vy'))] +
        [(f'r{v}', 'icr', c) for v, c in (('x', xp), ('nx', f'1-({xp})'), ('y', yp), ('ny', f'1-({yp})'))]))

    def renamed(name, compute, ins, outs, extras=(), icpar=None):
        """The inverse of a compute cell: the same subcircuit with data pins exchanged and clocks passed L1 L0 L3 L2. Extra pins (setter or
        retractor copies) pass through unchanged: under the renaming a retractor's copy two phases on becomes a setter's copy one phase before."""
        ex = ''.join(' ' + sig4(x) for x in extras)
        ports = ' '.join(sig4(x + 'i') for x in ins) + ' ' + ' '.join(sig4(x + 'o') for x in outs) + ex
        call = ' '.join(sig4(x + 'o') for x in outs) + ' ' + ' '.join(sig4(x + 'i') for x in ins) + ex
        caps = '\n'.join(f'C{pre}{x}{r} {pre}{x}i{r} nsub 4f' for x in ins for pre in ('', 'n') for r in ('T', 'C'))
        # the .ic parameters pass through with forward and reverse exchanged, as the renaming exchanges the networks
        par = '' if not icpar else ' icf=0 icr=0 ' + ' '.join(f'{v}=0' for v in icpar) + ' rst=0'
        pas = '' if not icpar else ' icf={icr} icr={icf} ' + ' '.join(f'{v}={{{v}}}' for v in icpar) + ' rst={rst}'
        return (f'.SUBCKT {name} {ports} L0 L1 L2 L3 nsub psub mw=1{par}\n'
                f'X0 {call} {RENAMED} nsub psub {compute} mw={{mw}}{pas}\n'
                f'{caps}\n'
                f'.ENDS {name}')

    return rf'''
* 4L.cir -- the 4LAL cell library. 4LAL is quad-rail 2LAL (Frank's quad rail, unnamed there; named here 2026-11-18).
* Copyright 2026 Zettaflops LLC. Written by Claude with Erik DeBenedictis. Generated by lib/gen4l.py: edit that, not this.
*
* SIGNALS. A 4LAL signal x is four wires: xT xC, the value as a 2LAL dual-rail pair (xT pulses with its power-clock when x = 1, xC is its electrical
* complement), and nxT nxC, the negation (pulsing when x = 0). In every cycle exactly one of xT and nxT pulses. Inverting is exchanging the two pairs.
*
* CELLS. Every cell is one phase wide: inputs on the phase of L0, outputs on L1. A cell at phase k gets the clocks rotated by k, as PHAS2 in 2L.cir
* (L1 L2 L3 L0 at the next phase, and so on). Port order: each input signal (T C nT nC), then each output signal, then L0 L1 L2 L3 nsub psub.
* Each cell's outputs determine its inputs (the cells are reversible), which is what lets the reverse t-gates return the inputs to rest.
* Frank's form: every t-gate runs from the clock, or from a carried line's node, straight to a data node; no internal nodes, nothing strands
* charge, setup and hold are zero, and cells abut in any order. A branch from a carried line x gated by g must never join an active output to an
* idle x: whenever g conducts and x is idle, the output is idle too (true of AND, OR, CNOT; not of Fredkin). (Series t-gates from the
* clock strand charge in 2LAL.)
* Cells carry no .ic for data; the bench writes it. A cell with internal nodes (setters and retractors) takes their starting values as
* parameters, at rest by default: icf=1 when its forward nodes hold a word at t = 0 (the cell at phase 1 or 2, counted from the phase
* whose clock rises at t = 0), icr=1 for its reverse nodes (phase 2 or 3), and the word's input values as 0/1.
* Every input rail carries 4f of wiring: PHAS2's, or a capacitor here where no PHAS2 reads it.
* UNCOMPUTE BY RENAMING. A Frank-form cell instantiated with its inputs and outputs exchanged and its clocks passed as L1 L0 L3 L2 is its inverse:
* its forward t-gates become the reverse ones and the reverse the forward. The ...U cells below are exactly that, one line each, plus 4f of
* wiring on their inputs: renaming moves the compute cell's wiring capacitors to its outputs, and without them an idle input floats lightly
* enough to follow a clock by capacitive coupling (0.12 V). Their outputs carry 4f twice; the cost is a little energy.
*
* The library is of named functions, each carrying its inputs through: reversible by construction, at the price of overhead. A circuit built from
* many cells repeats the carried lines and copies; a synthesizer removes that overhead.
*
{{DATASHEET}}

* L4_BUF -- buffer: one phase of a 4LAL shift register (two PHAS2). 8 t-gates.
.SUBCKT L4_BUF aiT aiC naiT naiC aoT aoC naoT naoC L0 L1 L2 L3 nsub psub mw=1
X0 aiT aiC aoT aoC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}
X1 naiT naiC naoT naoC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}
.ENDS L4_BUF

* L4_NOT -- inverter: the buffer with its output pairs exchanged. 8 t-gates, the same as the buffer: in 4LAL inversion is wiring, and a synthesizer
* folds it into whatever cell comes next; the cell exists to show that.
.SUBCKT L4_NOT aiT aiC naiT naiC aoT aoC naoT naoC L0 L1 L2 L3 nsub psub mw=1
X0 aiT aiC naoT naoC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}
X1 naiT naiC aoT aoC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}
.ENDS L4_NOT

* L4_CNOT -- controlled NOT: (c, t) -> (c, t XOR c). 24 t-gates. The control c is a buffer; the target is driven from c's carried copy (Frank's form) and returned to rest through c's input-side copy, one t-gate per path:
*     toT <- ncoT [ti] + coT [nti]      ntoT <- ncoT [nti] + coT [ti]        (C rails the same from the C rails)
*     tiT <- nciT [to] + ciT [nto]      ntiT <- nciT [nto] + ciT [to]
* It is its own inverse, so the reverse network is the forward one with inputs and outputs exchanged.
.SUBCKT L4_CNOT ciT ciC nciT nciC tiT tiC ntiT ntiC coT coC ncoT ncoC toT toC ntoT ntoC L0 L1 L2 L3 nsub psub mw=1
X0 ciT ciC coT coC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}      $ control: carried
X1 nciT nciC ncoT ncoC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}
XF1 toT  tiT  tiC  ncoT nsub psub PASS mw={{mw}}               $ forward, from the control's outputs
XF2 toT  ntiT ntiC coT  nsub psub PASS mw={{mw}}
XF3 ntoT ntiT ntiC ncoT nsub psub PASS mw={{mw}}
XF4 ntoT tiT  tiC  coT  nsub psub PASS mw={{mw}}
XF5 toC  tiT  tiC  ncoC nsub psub PASS mw={{mw}}
XF6 toC  ntiT ntiC coC  nsub psub PASS mw={{mw}}
XF7 ntoC ntiT ntiC ncoC nsub psub PASS mw={{mw}}
XF8 ntoC tiT  tiC  coC  nsub psub PASS mw={{mw}}
XR1 tiT  toT  toC  nciT nsub psub PASS mw={{mw}}               $ reverse, to the control's inputs
XR2 tiT  ntoT ntoC ciT  nsub psub PASS mw={{mw}}
XR3 ntiT ntoT ntoC nciT nsub psub PASS mw={{mw}}
XR4 ntiT toT  toC  ciT  nsub psub PASS mw={{mw}}
XR5 tiC  toT  toC  nciC nsub psub PASS mw={{mw}}
XR6 tiC  ntoT ntoC ciC  nsub psub PASS mw={{mw}}
XR7 ntiC ntoT ntoC nciC nsub psub PASS mw={{mw}}
XR8 ntiC toT  toC  ciC  nsub psub PASS mw={{mw}}
C0 tiT nsub 4f                                              $ the target's inputs are read by no PHAS2: their wiring here
C1 tiC nsub 4f
C2 ntiT nsub 4f
C3 ntiC nsub 4f
.ENDS L4_CNOT

* L4_ANDC -- AND with copy: (a, b) -> (a, b, y = a.b). 22 t-gates. a and b are carried; y is a new line:
*     yT <- aoT [bi]  (Frank's saved value: a's carried copy, gated by b)      nyT <- L1 [nai] + L1 [nbi]  (from the clock)
* A new line has no input side, so the cell has no reverse t-gates for y: y is returned to rest by whatever reads it, finally by L4_ANDU.
.SUBCKT L4_ANDC aiT aiC naiT naiC biT biC nbiT nbiC aoT aoC naoT naoC boT boC nboT nboC yoT yoC nyoT nyoC L0 L1 L2 L3 nsub psub mw=1
{andc}
.ENDS L4_ANDC

* L4_ANDU -- AND uncompute: (a, b, y = a.b) -> (a, b); y ends. L4_ANDC renamed: y is returned to rest through a's input-side copy gated by b's
* output (and ny from L0 gated by na, nb outputs). The bench must give it y = a.b.
{renamed('L4_ANDU', 'L4_ANDC', ['a', 'b', 'y'], ['a', 'b'])}

* L4_ORC -- OR with copy: (a, b) -> (a, b, y = a + b). 22 t-gates. ANDC with the rails exchanged: yT <- L1 [ai] + L1 [bi]; nyT <- naoT [nbi].
.SUBCKT L4_ORC aiT aiC naiT naiC biT biC nbiT nbiC aoT aoC naoT naoC boT boC nboT nboC yoT yoC nyoT nyoC L0 L1 L2 L3 nsub psub mw=1
{orc}
.ENDS L4_ORC

* L4_ORU -- OR uncompute: (a, b, y = a + b) -> (a, b). L4_ORC renamed.
{renamed('L4_ORU', 'L4_ORC', ['a', 'b', 'y'], ['a', 'b'])}

* L4_ANDG -- AND, gate only (for the synthesizer): y = a.b. 6 t-gates. It carries nothing: a and b are read (port roles r) and carried
* by others, and the product rail comes from a's buffered copy (role c: the output of whatever carries a in the same phase), Zulehner-19's
* Fig. 2b AND with its middle node Y2 = A shared with a's buffer, so nothing strands. Inverted literals and OR (De Morgan) are wiring:
*     yT <- acT [br]      nyT <- L1 [nar] + L1 [nbr]        (C rails the same from acC and L3)
.SUBCKT L4_ANDG arT arC narT narC acT acC nacT nacC brT brC nbrT nbrC yoT yoC nyoT nyoC L0 L1 L2 L3 nsub psub mw=1
{andg.text()}
.ENDS L4_ANDG

* L4_ANDGU -- its inverse (decompute y, Zulehner-19 Fig. 8b): L4_ANDG renamed. y (input side) is returned to rest through a's input-side copy
* (ac) gated by b's output side (br), ny through L0 gated by the outputs' na, nb (ar, br on the output side). The bench must give it y = a.b.
.SUBCKT L4_ANDGU yiT yiC nyiT nyiC acT acC nacT nacC arT arC narT narC brT brC nbrT nbrC L0 L1 L2 L3 nsub psub mw=1
X0 arT arC narT narC acT acC nacT nacC brT brC nbrT nbrC yiT yiC nyiT nyiC {RENAMED} nsub psub L4_ANDG mw={{mw}}
CyT yiT nsub 4f
CyC yiC nsub 4f
CnyT nyiT nsub 4f
CnyC nyiC nsub 4f
.ENDS L4_ANDGU

* L4_ANDZ -- AND, gate only, Zulehner-19's element as drawn (synth4l.py --element zulehner): y = a.b. 8 t-gates, Zulehner-19's count
* (2 per rail x 4 rails). y's product rail from the clock through a and b in series; the node m between them is internal. Their Example 1
* gives the series AND a second output Y2 = A to run it adiabatically when fully pipelined; their count has no t-gates for it, so m has
* no path back to rest when a falls (series t-gates from the clock strand charge in 2LAL).
*     yT <- L1 [ar] mT [br]      nyT <- L1 [nar] + L1 [nbr]        (C rails the same from L3)
.SUBCKT L4_ANDZ arT arC narT narC brT brC nbrT nbrC yoT yoC nyoT nyoC L0 L1 L2 L3 nsub psub mw=1
{andz.text()}
.ENDS L4_ANDZ

* L4_ANDZU -- its inverse (decompute y, Zulehner-19 Fig. 8b): L4_ANDZ renamed. y (input side) is returned to rest through L0 by a and b on the
* output side, in series.
.SUBCKT L4_ANDZU yiT yiC nyiT nyiC arT arC narT narC brT brC nbrT nbrC L0 L1 L2 L3 nsub psub mw=1
X0 arT arC narT narC brT brC nbrT nbrC yiT yiC nyiT nyiC {RENAMED} nsub psub L4_ANDZ mw={{mw}}
CyT yiT nsub 4f
CyC yiC nsub 4f
CnyT nyiT nsub 4f
CnyC nyiC nsub 4f
.ENDS L4_ANDZU

* L4_HA -- half adder: (a, b) -> (a, s = a XOR b, c = a.b). 30 t-gates: L4_CNOT (a controls b) and ANDC's carry line, from a's carried copy.
.SUBCKT L4_HA aiT aiC naiT naiC biT biC nbiT nbiC aoT aoC naoT naoC soT soC nsoT nsoC coT coC ncoT ncoC L0 L1 L2 L3 nsub psub mw=1
{ha.text()}
.ENDS L4_HA

* L4_HAU -- half adder uncompute: (a, s, c = a.b) -> (a, b). L4_HA renamed.
{renamed('L4_HAU', 'L4_HA', ['a', 's', 'c'], ['a', 'b'])}

* PERES, (a, b, c) -> (a, a XOR b, c XOR a.b), two ways:
* (1) Frank's form, three phases from the cells above, no new subcircuit: L4_HA (a, b -> a, s, t = a.b; c buffered), L4_CNOT (t controls c; a, s
*     buffered), L4_ANDU on (a, -s, t), since t = a.-s once s = a XOR b (pass s with its rails exchanged, in and out; c buffered). 108 t-gates
*     with the buffers, setup and hold zero.
* (2) L4_PERES1, one phase, 64 t-gates, below. c XOR a.b needs products of three literals, so c's networks have internal nodes: a pass node p
*     (charged iff a.b = 0, set from the clock through na or nb) and a flip node f (charged iff a.b = 1, set from a's carried copy through b).
*     They are returned to rest by retractors gated by a and b' = a XOR b two phases after the inputs (aq, bq), and the reverse network's nodes are
*     set by setters gated by a and b one phase before the inputs (ap, bp). So the cell has a setup and a hold of one phase: a and b must pass
*     unchanged through the phase before and the phase after (buffers there will do). The internal nodes' rest values are its only .ic.
.SUBCKT L4_PERES1 aiT aiC naiT naiC biT biC nbiT nbiC ciT ciC nciT nciC aoT aoC naoT naoC boT boC nboT nboC coT coC ncoT ncoC
+ apT apC napT napC bpT bpC nbpT nbpC aqT aqC naqT naqC bqT bqC nbqT nbqC L0 L1 L2 L3 nsub psub mw=1 icf=0 icr=0 va=0 vb=0 vc=0 rst=0
{pe_rst}
{pe.text()}
.ENDS L4_PERES1

* L4_OR3C -- OR3 with copy: (a, b, c) -> (a, b, c, y = a + b + c). The sum rail is three t-gates from the clock. The product rail, -a.-b.-c, is
* one literal too long for Frank's form, so it has an internal node x (-a.-b: a's negation copy through nb), and x is returned to rest with that
* copy through nb two phases after the inputs (bq): b has a hold of one phase. Its rest value is the cell's only .ic.
.SUBCKT L4_OR3C aiT aiC naiT naiC biT biC nbiT nbiC ciT ciC nciT nciC aoT aoC naoT naoC boT boC nboT nboC coT coC ncoT ncoC yoT yoC nyoT nyoC
+ bqT bqC nbqT nbqC L0 L1 L2 L3 nsub psub mw=1 icf=0 icr=0 va=0 vb=0 vc=0 rst=0
{o3_rst}
{o3.text()}
.ENDS L4_OR3C

* L4_OR3U -- OR3 uncompute: (a, b, c, y = a + b + c) -> (a, b, c). L4_OR3C renamed; its retractor becomes a setter, gated by b one phase before
* the inputs (bp): b has a setup of one phase.
{renamed('L4_OR3U', 'L4_OR3C', ['a', 'b', 'c', 'y'], ['a', 'b', 'c'], ['bp'], ['va', 'vb', 'vc'])}

* An OR of 9, two levels of OR3 (no new subcircuit; UT_4L_OR9.cir): phase 1, three L4_OR3C (g1 g2 g3); phase 2, L4_OR3C on (g1, g2, g3) gives y;
* then, to clean up, L4_OR3U on (g1, g2, g3, y) and three L4_OR3U on the inputs and g1 g2 g3. Holds and setups fall on carried lines.

* L4_FRED1 -- Fredkin, controlled swap: (c, x, y) -> (c, x', y'), x' = y and y' = x when c = 1, else unchanged. One phase, 88 t-gates.
* Not Frank's form: steering x' from c's carried copies would join an active output to an idle copy. Instead each data input charges a
* private copy of itself (one t-gate from the clock, so the copy is charged iff the input is 1), and c steers the copies to the outputs; the copy
* can only ever be joined to the output it drives, so it never takes charge from elsewhere. Retractors keep each copy joined to that output,
* gated by c two phases after the inputs (cq), so it falls with the output; the reverse network is the mirror (private copies of x' and y' on
* L0, steered back to the inputs, setters gated by c one phase before, cp). Setup and hold of one phase on c only; x and y have none.
.SUBCKT L4_FRED1 ciT ciC nciT nciC xiT xiC nxiT nxiC yiT yiC nyiT nyiC coT coC ncoT ncoC xoT xoC nxoT nxoC yoT yoC nyoT nyoC
+ cpT cpC ncpT ncpC cqT cqC ncqT ncqC L0 L1 L2 L3 nsub psub mw=1 icf=0 icr=0 vc=0 vx=0 vy=0 rst=0
{fr_rst}
{fr.text()}
.ENDS L4_FRED1
'''


# ---------------------------------------------------------------------------------------------------------------------- benches

# cell name -> (number of input pins, number of output pins, function on pin values, extra pins)
# cells whose internal nodes the bench initializes: their 0/1 value parameters, one per input pin in pin order (None: not needed)
ICPAR = {'L4_OR3C': ['va', 'vb', 'vc'], 'L4_OR3U': ['va', 'vb', 'vc', None], 'L4_PERES1': ['va', 'vb', 'vc'], 'L4_FRED1': ['vc', 'vx', 'vy']}
# cells whose internal nodes start at the same values whatever their inputs: they take only rst (their .ic or reset transistors)
RSTPAR = set()

CELLS = {
    'L4_BUF': (1, 1, lambda a: (a,)),
    'L4_NOT': (1, 1, lambda a: (1 - a,)),
    'L4_CNOT': (2, 2, lambda c, t: (c, t ^ c)),
    'L4_ANDC': (2, 3, lambda a, b: (a, b, a & b)),
    'L4_ANDU': (3, 2, lambda a, b, y: (a, b) if y == a & b else None),
    'L4_ORC': (2, 3, lambda a, b: (a, b, a | b)),
    'L4_ORU': (3, 2, lambda a, b, y: (a, b) if y == a | b else None),
    'L4_HA': (2, 3, lambda a, b: (a, a ^ b, a & b)),
    'L4_HAU': (3, 2, lambda a, s, c: (a, a ^ s) if c == a & (a ^ s) else None),
    'L4_PERES1': (3, 3, lambda a, b, c: (a, a ^ b, c ^ (a & b))),
    'L4_OR3C': (3, 4, lambda a, b, c: (a, b, c, a | b | c)),
    'L4_OR3U': (4, 3, lambda a, b, c, y: (a, b, c) if y == a | b | c else None),
    'L4_FRED1': (3, 3, lambda c, x, y: (c, y, x) if c else (c, x, y)),
}


class Col:
    """A 4-phase column: lanes (names, in order, present at nodes 0 and 4) and cells: phase -> [(cell, in pins, out pins, extras)].
    A pin is a lane name, '~lane' for its negation. Extras are (lane, node) signals passed after the outputs (setter/retractor copies)."""
    def __init__(self, name, lanes, cells=None):
        self.name, self.lanes, self.cells = name, lanes, cells or {}

    def nodes(self, word):
        """Lane values at nodes 0..4 for an input word (dict lane -> bit); also the lanes present at each node."""
        vals = [dict(word)]
        for k in range(4):
            cur, nxt = vals[-1], {}
            used = set()
            for cell, ins, outs, _ in self.cells.get(k, []):
                pin = [cur[p.lstrip('~')] ^ p.startswith('~') for p in ins]
                res = CELLS[cell][2](*pin)
                assert res is not None, (self.name, k, cell, pin)
                for p, v in zip(outs, res):
                    nxt[p.lstrip('~')] = v ^ p.startswith('~')
                used |= {p.lstrip('~') for p in ins}
            for x in cur:
                if x not in used:
                    nxt[x] = cur[x]
            vals.append(nxt)
        assert set(vals[4]) == set(self.lanes), (self.name, vals[4])
        return vals

    def subckt(self, word):
        """The column's subcircuit, with the .ic for a word held at cycle -1 (mid-flight on nodes 2 and 3)."""
        vals = self.nodes(word)
        ports = ' '.join(sig4(f'{x}0') for x in self.lanes) + ' ' + ' '.join(sig4(f'{x}4') for x in self.lanes)
        out = [f'.SUBCKT {self.name} {ports} L0 L1 L2 L3 nsub psub']
        ics, fets = [], []
        for k in range(4):
            for x in sorted(vals[k]):
                v = vals[k][x] if k in (2, 3) else None
                t, c = ('{gg}', '{vv}') if v in (None, 0) else ('{vv}', '{gg}')
                nt, nc = ('{gg}', '{vv}') if v in (None, 1) else ('{vv}', '{gg}')
                ics.append(f'.ic V({x}{k}T)={t} V({x}{k}C)={c} V(n{x}{k}T)={nt} V(n{x}{k}C)={nc}')
                fets += [rst_fet(w, lv == '{vv}') for w, lv in ((f'{x}{k}T', t), (f'{x}{k}C', c), (f'n{x}{k}T', nt), (f'n{x}{k}C', nc))]
        out += rst_guard('\n'.join(ics), fets).split('\n')
        for k in range(4):
            used = set()
            for j, (cell, ins, outs, extras) in enumerate(self.cells.get(k, [])):
                def s(p, node):
                    x = p.lstrip('~')
                    return (f'n{x}{node}T n{x}{node}C {x}{node}T {x}{node}C' if p.startswith('~') else sig4(f'{x}{node}'))
                pins = [s(p, k) for p in ins] + [s(p, k + 1) for p in outs] + [s(x, n) for x, n in extras]
                par = ''
                if cell in ICPAR:       # phase k+1's clock is high at t = 0 for k = 1, 2 (forward nodes); phase k's for k = 2, 3 (reverse)
                    vin = [vals[k][p.lstrip('~')] ^ p.startswith('~') for p in ins]
                    par = f' icf={int(k in (1, 2))} icr={int(k in (2, 3))} ' + ' '.join(f'{n}={v}' for n, v in zip(ICPAR[cell], vin) if n)
                    par += ' rst={rst}'
                elif cell in RSTPAR:
                    par = ' rst={rst}'
                out.append(f'XC{k}{j} {" ".join(pins)} {CLK[k]} nsub psub {cell}{par}')
                used |= {p.lstrip('~') for p in ins}
            for x in sorted(vals[k]):
                if x not in used:
                    out.append(f'XB{k}{x} {sig4(f"{x}{k}")} {sig4(f"{x}{k + 1}")} {CLK[k]} nsub psub L4_BUF')
        out.append(f'.ENDS {self.name}')
        return '\n'.join(out), vals


def bit(node):
    return f'vecmax(utm*(v({node}T)-v({node}C))) + vecmin(utm*(v({node}T)-v({node}C))) gt 0'


def cycles(order):
    """A ring's order is one cycle of (col, lane), or a list of cycles (each lane of a cycle feeds the next; a cycle of one feeds itself)."""
    return order if order and isinstance(order[0], list) else [order]


def prev_map(order):
    """(col, lane) -> the (col, lane) whose node 4 feeds its node 0."""
    return {e: cyc[(i - 1) % len(cyc)] for cyc in cycles(order) for i, e in enumerate(cyc)}


TAIL = '$myname,$num_threads,MD,$&pMD,sin,$&psine,Vp,$&pVdd,f,$&pHz,'


def bench(name, m, title, intro, rings, checks, plot, cycles_note='', periods=5):
    """rings: list of (prefix, [(col, lane), ...] in ring order, {col name: Col}, initial word {(col, lane): bit}).
    checks: list of dict(label, ins=[(col, lane, node)], outs=[...], want=[control-language expression in i0, i1, ...], py=function)."""
    subckts, insts, where = [], [], {}
    for prefix, order, cols, init in rings:
        for cname, col in cols.items():
            word = {x: init[(cname, x)] for x in col.lanes}
            text, _ = col.subckt(word)
            subckts.append(text)
        link = {}                                  # (col, lane) -> (input net, output net)
        flat = [e for cyc in cycles(order) for e in cyc]
        idx, prev = {e: i for i, e in enumerate(flat)}, prev_map(order)
        for e in flat:
            link[e] = (f'{prefix}{idx[prev[e]]}', f'{prefix}{idx[e]}')
        for cname, col in cols.items():
            ins = ' '.join(sig4(link[(cname, x)][0]) for x in col.lanes)
            outs = ' '.join(sig4(link[(cname, x)][1]) for x in col.lanes)
            insts.append(f'X{cname} {ins} {outs} L0 L1 L2 L3 nsub psub {cname}')
            for x in col.lanes:
                where[(cname, x, 0)] = link[(cname, x)][0]
                where[(cname, x, 4)] = link[(cname, x)][1]

    def node(c, x, k):
        """The hierarchical name of lane x (or its negation, 'n' + x) of column c at node k; nodes 0 and 4 are the ring's links."""
        neg, lane = (x.startswith('n'), x[1:]) if x.startswith('n') else (False, x)
        if (c, lane, k) in where:
            return f'x9.{"n" if neg else ""}{where[(c, lane, k)]}'.lower()
        return f'x9.x{c}.{x}{k}'.lower()

    # the ring maps (python), for the coverage note
    def run(order, cols, init, ncyc):
        state = dict(init)                         # (col, lane) -> word held at cycle -1
        seen = []
        for cyc in range(-1, ncyc):
            outs = {}
            for cname, col in cols.items():
                vals = col.nodes({x: state[(cname, x)] for x in col.lanes})
                for k in range(5):
                    for x, v in vals[k].items():
                        outs[(cname, x, k)] = v
            if cyc >= 0:
                seen.append(outs)
            state = {e: outs[(*p, 4)] for e, p in prev_map(order).items()}
        return seen

    ctl = [f'.control', f'if floor(pMD+.5) = {m}', 'setcs fnut="$myname+UNITTEST$ext"', 'let utverb = 1', 'let tck = pPer/8']
    covnotes = []
    for ch in checks:
        lab = ch['label']
        nin, nout = len(ch['ins']), len(ch['outs'])
        last = max(k for _, _, k in ch['ins'] + ch['outs'])
        ncyc_expr = '2*prds' if last <= 2 else '2*prds - 1'      # node k's window ends at tick k + 1.75 of the cycle
        ring = ch['ring']
        prefix, order, cols, init = ring
        seen = run(order, cols, init, 20)
        words = [tuple(s[(c, x, k)] for c, x, k in ch['ins']) for s in seen]
        covnotes.append(f'{lab}: inputs by cycle {" ".join("".join(map(str, w)) for w in words[:10])}')
        nw = 2 ** nin if nin <= 4 else 0             # coverage counters for up to 4 inputs; wider words are in the CSV rows
        ctl += [f'* ---- {lab}', 'let utfail = 0', 'let utn = 0'] + [f'let utw{w} = 0' for w in range(nw)]
        ctl += ['let utk = 0', f'while utk lt {ncyc_expr}']
        reads = [('i', j, c, x, k) for j, (c, x, k) in enumerate(ch['ins'])] + [('o', j, c, x, k) for j, (c, x, k) in enumerate(ch['outs'])]
        for kind, j, c, x, k in reads:
            ctl += [f'  let utm = (time ge (utk*4 + {k + 1.25})*tck) & (time le (utk*4 + {k + 1.75})*tck)',
                    f'  let ut{kind}{j} = {bit(node(c, x, k))}',
                    f'  let ut{kind}{j}n = {bit(node(c, "n" + x, k))}']
        conds = []
        for j, w in enumerate(ch['want']):
            e = w
            for jj in range(nin):
                e = e.replace(f'i{jj}', f'uti{jj}')
            ctl.append(f'  let ute{j} = {e}')
            conds.append(f'(uto{j} eq ute{j})')
        conds += [f'(ut{kind}{j}n ne ut{kind}{j})' for kind, j, *_ in reads]
        ctl.append(f'  let utok = {" & ".join(conds)}')
        ctl.append('  let utn = utn + 1')
        if nw:
            ctl.append('  let utw = ' + ' + '.join(f'{2 ** (nin - 1 - j)}*uti{j}' for j in range(nin)))
        for w in range(nw):
            ctl += [f'  if utw eq {w}', f'    let utw{w} = utw{w} + 1', '  end']
        A = ','.join(f'$&uti{j}' for j in range(nin))
        got = ''.join(f'$&uto{j}' for j in range(nout))
        want = ''.join(f'$&ute{j}' for j in range(nout))
        ctl += ['  if utverb eq 1',
                f'    echo "* UT$&pMD $&loop,CHECK,{lab},fwd,yvar,$&pyvar,per,$&utk,in,{A},got,{got},want,{want},pass,$&utok,{TAIL}">>"$dir$sep$fnut"',
                f'    echo "* UT$&pMD $&loop,CHECK,{lab},fwd,yvar,$&pyvar,per,$&utk,in,{A},got,{got},want,{want},pass,$&utok,{TAIL}">>$fnut',
                '  end', '  if utok eq 0', '    let utfail = utfail + 1',
                f'    echo "UNIT FAIL {lab} cycle $&utk : in {A} got {got} want {want}"', '  end', '  let utk = utk + 1', 'end',
                f'echo "UNITTEST {lab}  $&utn checks  $&utfail failures"',
                f'echo "UTCOVER {lab} words ' + ' '.join(f'{w:0{nin}b}:$&utw{w}' for w in range(nw)) + '"',
                f'echo "* UT$&pMD $&loop,TOTAL,{lab},fwd,yvar,$&pyvar,checks,$&utn,fails,$&utfail,{TAIL}">>"$dir$sep$fnut"',
                f'echo "* UT$&pMD $&loop,TOTAL,{lab},fwd,yvar,$&pyvar,checks,$&utn,fails,$&utfail,{TAIL}">>$fnut']
    ctl += ['meas tran utEcy INTEG v(16) from=$&pPer to=$&pW', 'let utEcy = utEcy/$&pPds',
            f'echo "UTENERGY {name} yvar $&pyvar Ecy $&utEcy"',
            f'gnuplot $dir4lal$&loop+4L$&pMD', f'+ title "4LAL {title} unit test Md $&pMD, $&pHz Hz, $&pVdd V"',
            '+ v(p0)+22 v(p1)+20 v(p2)+18 v(p3)+16', '+ (integ(v(16))*5e12)+12                                    $ cumulative energy; 5e12 is a display scale']
    off = 8
    for c, x, k in plot:
        ctl.append(f'+ v({node(c, x, k)}T){off:+d}                        $ {c} lane {x} node {k}')
        off -= 2
    ctl += ['end', '.endc', '', '.inc aaend.cir']

    head = f'''
  Adiabatic Analysis (AA) application $ run interactively or with ngspice -b {name}.cir

.param M={m} CKT=3 Vp=1.9V   Hz=1e6    T=27  TST=2  wX=1  ww=500e-9   ll=150e-9   Cw=.01p     Cb=0       yl=0         yn=-1  yh=0        xl=-5e6     xn=1  xh=-5e6  periods={periods}  rst=0  $ 4LAL {title} unit test ({name}.cir). Self-checks.

.inc aa.cir
.inc 2L.cir
.inc 4L.cir

* Reset (rst=1): in place of every .ic, a transistor ties the wire to the rail it starts at (nFET to GND, pFET to Vp), on for the first
* twentieth of a tick, off by the tenth. rst=0 (default): the .ic as before, and no reset transistors.
.global rst rstn
.if (rst == 1)
Vrst rst 0 PWL(0 {{vv}} {{0.05*tick}} {{vv}} {{0.1*tick}} {{gg}})
Vrstn rstn 0 PWL(0 {{gg}} {{0.05*tick}} {{gg}} {{0.1*tick}} {{vv}})
.endif

* {name}.cir -- M={m}: {intro}
* Generated by lib/gen4l.py (Claude, 2026-11-18, at Erik's request): edit that, not this.
* The bench: a ring of 4-phase columns (one 2LAL cycle of 4 ticks each); each lane's node 4 feeds the next lane's node 0, in the ring order
* below. Buffers (L4_BUF) wherever a lane has no cell. The .ic is the bench's: the word each column held at cycle -1, mid-flight on nodes 2 and 3
* (whose clocks are high at t = 0), everything else at rest; cells carry none (but L4_PERES1's internal nodes, at rest).
* The check, every 2LAL cycle: each signal read as the sign of T - C over the middle of its node's high window (node k: ticks k+1.25 to k+1.75
* of the cycle); outputs against their functions, and every negation rail opposite its value rail. CSV rows.
''' + ''.join(f'*   {n}\n' for n in covnotes) + cycles_note
    for prefix, order, cols, init in rings:
        head += f'*   ring {prefix}: ' + '; '.join(' -> '.join(f'{c}.{x}' for c, x in cyc) + (' -> itself' if len(cyc) == 1 else '')
                                                  for cyc in cycles(order)) + '\n'
    body = '\n\n'.join(subckts)
    top = f'''
.SUBCKT UTRING{m} L0 L1 L2 L3 nsub psub
{chr(10).join(insts)}
.ENDS UTRING{m}

X9 P0 P1 P2 P3 70 71 UTRING{m}                                 $ M={m} {title} unit test ({name}.cir)
'''
    write(name + '.cir', head + '\n' + body + '\n' + top + '\n' + '\n'.join(ctl))


def cover(order, cols, ins, n_need, ncyc=9):
    """An initial word (cycle -1) for which a check's inputs take every value within ncyc cycles."""
    keys = [e for cyc in cycles(order) for e in cyc]
    for bits in itertools.product((0, 1), repeat=len(keys)):
        init = dict(zip(keys, bits))
        state, seen = dict(init), set()
        try:
            for cyc in range(-1, ncyc):
                outs = {}
                for cname, col in cols.items():
                    vals = col.nodes({x: state[(cname, x)] for x in col.lanes})
                    for k in range(5):
                        for x, v in vals[k].items():
                            outs[(cname, x, k)] = v
                if cyc >= 0:
                    seen.add(tuple(outs[i] for i in ins))
                state = {e: outs[(*p, 4)] for e, p in prev_map(order).items()}
        except AssertionError:
            continue
        if len(seen) == n_need:
            return init
    raise SystemExit('no covering start')


def one_line(name, m, cell, title, f_text, want):
    a = Col('UTCOLA', ['a'], {1: [(cell, ['a'], ['a'], [])]})
    b = Col('UTCOLB', ['a'])
    order = [('UTCOLA', 'a'), ('UTCOLB', 'a')]
    cols = {'UTCOLA': a, 'UTCOLB': b}
    ins = [('UTCOLA', 'a', 1)]
    init = cover(order, cols, ins, 2)
    ring = ('r', order, cols, init)
    bench(name, m, title, f'unit test of {cell} (4L.cir), {f_text}.', [ring],
          [dict(label=cell, ring=ring, ins=ins, outs=[('UTCOLA', 'a', 2)], want=[want])],
          [('UTCOLA', 'a', 1), ('UTCOLA', 'na', 1), ('UTCOLA', 'a', 2), ('UTCOLA', 'na', 2)])


def two_line_ring(cells_a, lanes=('a', 'b')):
    a = Col('UTCOLA', list(lanes), cells_a)
    b = Col('UTCOLB', list(lanes))
    order = [('UTCOLA', x) for x in lanes] + [('UTCOLB', x) for x in lanes]
    return order, {'UTCOLA': a, 'UTCOLB': b}


def main():
    write('4L.cir', lib())
    one_line('UT_4L_BUF', 405, 'L4_BUF', 'L4_BUF', 'output = input', 'i0')
    one_line('UT_4L_NOT', 415, 'L4_NOT', 'L4_NOT', 'output = NOT input', 'i0 eq 0')

    # CNOT: control lane e, target lane d (a ring with one CNOT)
    order, cols = two_line_ring({1: [('L4_CNOT', ['e', 'd'], ['e', 'd'], [])]}, ('d', 'e'))
    ins = [('UTCOLA', 'e', 1), ('UTCOLA', 'd', 1)]
    ring = ('r', order, cols, cover(order, cols, ins, 4))
    bench('UT_4L_CNOT', 425, 'L4_CNOT', 'unit test of L4_CNOT (4L.cir), (c, t) -> (c, t XOR c).', [ring],
          [dict(label='L4_CNOT', ring=ring, ins=ins, outs=[('UTCOLA', 'e', 2), ('UTCOLA', 'd', 2)], want=['i0', 'i0 ne i1'])],
          [('UTCOLA', 'e', 1), ('UTCOLA', 'd', 1), ('UTCOLA', 'e', 2), ('UTCOLA', 'd', 2)])

    # AND and OR with copy, and their uncompute by renaming, in one column: compute at phase 1, uncompute at phase 3
    for cname, m, f, sym in (('AND', 435, 'i0 & i1', '.'), ('OR', 445, 'i0 | i1', '+')):
        order, cols = two_line_ring({1: [(f'L4_{cname}C', ['a', 'b'], ['a', 'b', 'y'], [])],
                                     3: [(f'L4_{cname}U', ['a', 'b', 'y'], ['a', 'b'], [])]})
        ins = [('UTCOLA', 'a', 1), ('UTCOLA', 'b', 1)]
        ring = ('r', order, cols, cover(order, cols, ins, 4))
        bench(f'UT_4L_{cname}', m, f'L4_{cname}C/U',
              f'unit test of L4_{cname}C, (a, b) -> (a, b, a{sym}b), and L4_{cname}U, its inverse by renaming pins (4L.cir): '
              f'compute at phase 1, y buffered at phase 2, uncompute at phase 3.', [ring],
              [dict(label=f'L4_{cname}C', ring=ring, ins=ins, outs=[('UTCOLA', 'a', 2), ('UTCOLA', 'b', 2), ('UTCOLA', 'y', 2)],
                    want=['i0', 'i1', f]),
               dict(label=f'L4_{cname}U', ring=ring, ins=[('UTCOLA', 'a', 3), ('UTCOLA', 'b', 3), ('UTCOLA', 'y', 3)],
                    outs=[('UTCOLA', 'a', 4), ('UTCOLA', 'b', 4)], want=['i0', 'i1'])],
              [('UTCOLA', 'a', 1), ('UTCOLA', 'b', 1), ('UTCOLA', 'y', 2), ('UTCOLA', 'y', 3), ('UTCOLA', 'a', 4), ('UTCOLA', 'b', 4)])

    # half adder and its uncompute
    order, cols = two_line_ring({1: [('L4_HA', ['a', 'b'], ['a', 'b', 'c'], [])], 3: [('L4_HAU', ['a', 'b', 'c'], ['a', 'b'], [])]})
    ins = [('UTCOLA', 'a', 1), ('UTCOLA', 'b', 1)]
    ring = ('r', order, cols, cover(order, cols, ins, 4))
    bench('UT_4L_HA', 455, 'L4_HA/HAU',
          'unit test of L4_HA, (a, b) -> (a, a XOR b, a.b), and L4_HAU, its inverse by renaming pins (4L.cir): compute at phase 1, '
          'uncompute at phase 3 (lane b carries the sum between them).', [ring],
          [dict(label='L4_HA', ring=ring, ins=ins, outs=[('UTCOLA', 'a', 2), ('UTCOLA', 'b', 2), ('UTCOLA', 'c', 2)],
                want=['i0', 'i0 ne i1', 'i0 & i1']),
           dict(label='L4_HAU', ring=ring, ins=[('UTCOLA', 'a', 3), ('UTCOLA', 'b', 3), ('UTCOLA', 'c', 3)],
                outs=[('UTCOLA', 'a', 4), ('UTCOLA', 'b', 4)], want=['i0', 'i0 ne i1'])],
          [('UTCOLA', 'a', 1), ('UTCOLA', 'b', 1), ('UTCOLA', 'b', 2), ('UTCOLA', 'c', 2), ('UTCOLA', 'a', 4), ('UTCOLA', 'b', 4)])

    # Peres both ways, two rings in one bench
    lanes = ['a', 'b', 'c']
    fa = Col('UTCOLFA', lanes, {1: [('L4_HA', ['a', 'b'], ['a', 'b', 't'], [])],
                                2: [('L4_CNOT', ['t', 'c'], ['t', 'c'], [])],
                                3: [('L4_ANDU', ['a', '~b', 't'], ['a', '~b'], [])]})
    sa = Col('UTCOLSA', lanes, {1: [('L4_PERES1', ['a', 'b', 'c'], ['a', 'b', 'c'], [('a', 0), ('b', 0), ('a', 3), ('b', 3)])]})
    rings, checks = [], []
    for prefix, colA, cb, lab, onode in (('f', fa, 'UTCOLFB', 'PERES3', 4), ('s', sa, 'UTCOLSB', 'L4_PERES1', 2)):
        cols = {colA.name: colA, cb: Col(cb, lanes)}
        order = [(colA.name, x) for x in lanes] + [(cb, x) for x in lanes]
        ins = [(colA.name, x, 1) for x in lanes]
        ring = (prefix, order, cols, cover(order, cols, ins, 8, ncyc=9))
        rings.append(ring)
        checks.append(dict(label=lab, ring=ring, ins=ins, outs=[(colA.name, x, onode) for x in lanes],
                           want=['i0', 'i0 ne i1', 'i2 ne (i0 & i1)']))
    bench('UT_4L_PERES', 465, 'Peres (both ways)',
          'unit test of the Peres gate, (a, b, c) -> (a, a XOR b, c XOR a.b), two ways in two rings (4L.cir): ring f, Frank\'s form over three '
          'phases (L4_HA, L4_CNOT, L4_ANDU on -s), checked from node 1 to node 4; ring s, L4_PERES1 in one phase with setters and retractors '
          '(its neighbors are buffers, which supply the copies one phase before and two after), checked from node 1 to node 2.',
          rings, checks,
          [('UTCOLFA', 'a', 1), ('UTCOLFA', 'b', 1), ('UTCOLFA', 'c', 1), ('UTCOLFA', 'c', 4), ('UTCOLSA', 'c', 1), ('UTCOLSA', 'c', 2)])
    # Fredkin, one phase; c's copies one phase before and two after come from the buffers around it
    lanes = ['c', 'x', 'y']
    order, cols = two_line_ring({1: [('L4_FRED1', lanes, lanes, [('c', 0), ('c', 3)])]}, lanes)
    ins = [('UTCOLA', x, 1) for x in lanes]
    ring = ('r', order, cols, cover(order, cols, ins, 8))
    bench('UT_4L_FRED', 475, 'L4_FRED1',
          'unit test of L4_FRED1 (4L.cir), the Fredkin gate (c, x, y) -> (c, x\', y\'), x and y exchanged when c = 1, one phase with setters and '
          'retractors on private copies of the data (its neighbors are buffers, which supply c one phase before and two after).', [ring],
          [dict(label='L4_FRED1', ring=ring, ins=ins, outs=[('UTCOLA', x, 2) for x in lanes],
                want=['i0', '(i0 & i2) | ((i0 eq 0) & i1)', '(i0 & i1) | ((i0 eq 0) & i2)'])],
          [('UTCOLA', 'c', 1), ('UTCOLA', 'x', 1), ('UTCOLA', 'y', 1), ('UTCOLA', 'x', 2), ('UTCOLA', 'y', 2)])

    # OR3 with copy and its uncompute
    lanes = ['a', 'b', 'c']
    order, cols = two_line_ring({1: [('L4_OR3C', lanes, lanes + ['y'], [('b', 3)])],
                                 3: [('L4_OR3U', lanes + ['y'], lanes, [('b', 2)])]}, lanes)
    cols['UTCOLB'].cells = {1: [('L4_NOT', ['a'], ['a'], [])]}     # a shift ring of 6 shows only 6 words; an inverter lengthens the pattern
    ins = [('UTCOLA', x, 1) for x in lanes]
    ring = ('r', order, cols, cover(order, cols, ins, 8, ncyc=19))
    bench('UT_4L_OR3', 485, 'L4_OR3C/U',
          'unit test of L4_OR3C, (a, b, c) -> (a, b, c, a+b+c), and L4_OR3U, its inverse by renaming pins (4L.cir): compute at phase 1, '
          'y buffered at phase 2, uncompute at phase 3; the buffers hold b for OR3C\'s retractor and OR3U\'s setter.', [ring],
          [dict(label='L4_OR3C', ring=ring, ins=ins, outs=[('UTCOLA', 'y', 2)] + [('UTCOLA', x, 2) for x in lanes],
                want=['i0 | i1 | i2', 'i0', 'i1', 'i2']),
           dict(label='L4_OR3U', ring=ring, ins=[('UTCOLA', x, 3) for x in lanes + ['y']], outs=[('UTCOLA', x, 4) for x in lanes],
                want=['i0', 'i1', 'i2'])],
          [('UTCOLA', 'a', 1), ('UTCOLA', 'b', 1), ('UTCOLA', 'c', 1), ('UTCOLA', 'y', 2), ('UTCOLA', 'ny', 2)], periods=10)

    # OR of 9, two levels of OR3, computed and uncomputed in one column
    ins9 = ['a', 'b', 'c', 'd', 'e', 'f', 'h', 'j', 'k']
    grp = [('a', 'b', 'c', 'ga'), ('d', 'e', 'f', 'gb'), ('h', 'j', 'k', 'gc')]
    g = ['ga', 'gb', 'gc']
    colA = Col('UTCOLA', ins9, {
        0: [('L4_OR3C', [p, q, r], [p, q, r, o], [(q, 2)]) for p, q, r, o in grp],
        1: [('L4_OR3C', g, g + ['y'], [('gb', 3)])],
        2: [('L4_OR3U', g + ['y'], g, [('gb', 1)])],
        3: [('L4_OR3U', [p, q, r, o], [p, q, r], [(q, 2)]) for p, q, r, o in grp]})
    cols = {'UTCOLA': colA, 'UTCOLB': Col('UTCOLB', ins9)}
    order = [('UTCOLA', x) for x in ins9] + [('UTCOLB', x) for x in ins9]
    init = cover_best(order, cols, [[('UTCOLA', x, 0) for x in grp[i][:3]] for i in range(3)] + [[('UTCOLA', x, 1) for x in g]], 19)
    ring = ('r', order, cols, init)
    i9 = {x: f'i{j}' for j, x in enumerate(ins9)}
    bench('UT_4L_OR9', 495, 'OR9 (two levels of OR3)',
          'unit test of an OR of 9 as two levels of OR3 (4L.cir), computed and uncomputed in one column: phase 0, three L4_OR3C (g1 g2 g3); '
          'phase 1, L4_OR3C on g1 g2 g3 gives y; phase 2, L4_OR3U removes y; phase 3, three L4_OR3U remove g1 g2 g3. Every setup and hold '
          'falls on a line carried inside the column. 20 cycles; 512 words cannot all be seen, so the start is chosen to show each OR3 as many '
          'input words as possible.', [ring],
          [dict(label='OR9', ring=ring, ins=[('UTCOLA', x, 0) for x in ins9],
                outs=[('UTCOLA', o, 1) for *_, o in grp] + [('UTCOLA', 'y', 2)] + [('UTCOLA', x, 4) for x in ins9],
                want=[f'{i9[p]} | {i9[q]} | {i9[r]}' for p, q, r, _ in grp] + [' | '.join(i9[x] for x in ins9)] + [i9[x] for x in ins9])],
          [('UTCOLA', 'ga', 1), ('UTCOLA', 'gb', 1), ('UTCOLA', 'gc', 1), ('UTCOLA', 'y', 2), ('UTCOLA', 'ny', 2)], periods=10)

    # 3-bit incrementer and decrementer (Erik, 2026-11-25): a counter ring, one column, each lane feeding itself, so the word counts once per
    # cycle and shows all 8 values in 8 cycles. Lane a is bit 0. x + 1 = (-a, a ^ b, c ^ a.b): L4_PERES1 then a NOT on a (wiring, in place
    # of a buffer, after Peres's hold of a). x - 1 = -((-x) + 1): the same cells with every Peres pin crossed (its copies too), no new t-gates.
    lanes = ['a', 'b', 'c']
    rings, checks = [], []
    for prefix, cname, neg, lab, want in (
            ('i', 'UTCOLINC', '', 'INC3', ['i0 eq 0', 'i0 ne i1', 'i2 ne (i0 & i1)']),
            ('d', 'UTCOLDEC', '~', 'DEC3', ['i0 eq 0', 'i1 eq i0', 'i2 ne ((i0 eq 0) & (i1 eq 0))'])):
        pins = [neg + x for x in lanes]
        col = Col(cname, lanes, {1: [('L4_PERES1', pins, pins, [(neg + 'a', 0), (neg + 'b', 0), (neg + 'a', 3), (neg + 'b', 3)])],
                                 3: [('L4_NOT', ['a'], ['a'], [])]})
        order = [[(cname, x)] for x in lanes]
        cols = {cname: col}
        ins = [(cname, x, 1) for x in lanes]
        ring = (prefix, order, cols, cover(order, cols, ins, 8, ncyc=9))
        rings.append(ring)
        checks.append(dict(label=lab, ring=ring, ins=ins, outs=[(cname, x, 4) for x in lanes], want=want))
    bench('UT_4L_INC3', 1345, '3-bit incrementer and decrementer',
          'a 3-bit incrementer and decrementer as counters (4L.cir), each a ring of one column whose three lanes feed themselves, so the word '
          'steps once per cycle. Lane a is bit 0 (UTCOVER words are a b c). Increment: L4_PERES1 at phase 1, (a, b, c) -> (a, a XOR b, '
          'c XOR a.b), then L4_NOT on a at phase 3 (wiring, in place of a buffer). Decrement, x - 1 = NOT(NOT(x) + 1): the same two cells, '
          'every Peres pin and copy taken from the negation rails. Checked from node 1 to node 4 (the next cycle\'s node 0).',
          rings, checks,
          [('UTCOLINC', 'a', 1), ('UTCOLINC', 'b', 1), ('UTCOLINC', 'c', 1), ('UTCOLDEC', 'a', 1), ('UTCOLDEC', 'b', 1),
           ('UTCOLDEC', 'c', 1)])

    # the datasheet, at the top of 4L.cir
    text = open(os.path.join(LIBDIR, '4L.cir'), newline='').read().replace('\r\n', '\n')
    write('4L.cir', text.replace('{DATASHEET}', datasheet(text)))
    print('wrote 4L.cir and UT_4L_BUF NOT CNOT AND OR HA PERES FRED OR3 OR9 INC3')


def tgates(text):
    """t-gates per subcircuit of the library text: PASS 1, PHAS2 4, an L4_ cell its own count."""
    subs, cur = {}, None
    for ln in text.split('\n'):
        w = ln.split('$')[0].split()
        if not w:
            continue
        if w[0].upper() == '.SUBCKT':
            cur = w[1]
            subs[cur] = []
        elif w[0].upper() == '.ENDS':
            cur = None
        elif cur and w[0][0] in 'Xx' and not w[0].startswith('xRS'):     # reset transistors (rst=1) are not t-gates
            subs[cur].append([t for t in w if '=' not in t][-1])
    memo = {}

    def count(name):
        if name not in memo:
            memo[name] = sum(1 if c == 'PASS' else 4 if c == 'PHAS2' else count(c) for c in subs[name])
        return memo[name]
    return {n: count(n) for n in subs}


def datasheet(text):
    """The DATASHEET block for 4L.cir. Each row: name, H, W, offsets, lines per phase column (offsets applied), private internal
    wires (the setter/retractor nodes: zero when they coincide with lines the circuit carries anyway), t-gates (None: not built),
    function."""
    n = tgates(text)
    buf = n['L4_BUF']
    rows = [
        ('L4_BUF', 1, 1, '', [1], 0, n['L4_BUF'], 'a -> a'),
        ('L4_NOT', 1, 1, '', [1], 0, n['L4_NOT'], 'a -> -a (wiring)'),
        ('L4_CNOT', 2, 1, '', [2], 0, n['L4_CNOT'], '(c, t) -> (c, t^c)'),
        ('L4_ANDC', 3, 1, '', [3], 0, n['L4_ANDC'], '(a, b) -> (a, b, a.b)'),
        ('L4_ANDU', 3, 1, '', [3], 0, n['L4_ANDU'], 'inverse of ANDC'),
        ('L4_ORC', 3, 1, '', [3], 0, n['L4_ORC'], '(a, b) -> (a, b, a+b)'),
        ('L4_ORU', 3, 1, '', [3], 0, n['L4_ORU'], 'inverse of ORC'),
        ('L4_ANDG', 3, 1, '', [3], 0, n['L4_ANDG'], 'y = a.b, reading a, b (gate only)'),
        ('L4_ANDGU', 3, 1, '', [3], 0, n['L4_ANDGU'], 'inverse of ANDG'),
        ('L4_ANDZ', 3, 1, '', [3], 2, n['L4_ANDZ'], 'y = a.b, reading a, b (Zulehner-19, series)'),
        ('L4_ANDZU', 3, 1, '', [3], 2, n['L4_ANDZU'], 'inverse of ANDZ'),
        ('L4_HA', 3, 1, '', [3], 0, n['L4_HA'], '(a, b) -> (a, a^b, a.b)'),
        ('L4_HAU', 3, 1, '', [3], 0, n['L4_HAU'], 'inverse of HA'),
        ('L4_OR3C', 4, 1, 'hold b:1', [4], 2, n['L4_OR3C'], '(a, b, c) -> (a, b, c, a+b+c)'),
        ('L4_OR3U', 4, 1, 'setup b:1', [4], 2, n['L4_OR3U'], 'inverse of OR3C'),
        ('L4_PERES1', 3, 1, "setup a:1 b:1; hold a:1 b':1", [3], 8, n['L4_PERES1'], '(a, b, c) -> (a, a^b, c^a.b)'),
        ('L4_FRED1', 3, 1, 'setup c:1; hold c:1', [3], 16, n['L4_FRED1'], '(c, x, y) -> (c, x, y), x<->y if c'),
        ('Peres, Frank', 4, 3, "c in +1; c' out -1", [3, 4, 3], 0,
         n['L4_HA'] + n['L4_CNOT'] + 2 * buf + n['L4_ANDU'], 'HA; CNOT(t->c); ANDU(a,-s,t)'),
        ('OR9 compute', 12, 2, 'a-k out -1; hold g2:1', [12, 4], 8, 4 * n['L4_OR3C'], '3 x OR3C; OR3C(g1,g2,g3)'),
        ('OR9 uncompute', 12, 2, 'a-k in +1; setup g2:1', [4, 12], 8, 4 * n['L4_OR3U'], 'the compute, renamed'),
    ]
    out = ['* DATASHEET.',
           '* Dimensions H x W [offsets]. H: 4LAL lines high, the most lines crossing any phase boundary of the cell (inputs and outputs',
           '* included). W: phases from the first input received to the last output delivered. Offsets, in phases, relative to those: an',
           '* input that may arrive later (in +1), an output delivered earlier (out -1); setup line:s, the line must arrive unchanged through',
           '* the s phases before the inputs; hold line:h, it must continue unchanged through the h phases after the outputs ("unchanged"',
           '* includes being carried by a neighbor: a control, an AND input). Bounding box: from the earliest setup to the latest hold.',
           '* A cell with no offsets abuts anything.',
           '* Area in wire ticks (one phase is one tick; a line is 4 wires): the wires of each phase column, the larger side of the column',
           '* with the offsets applied, summed over the columns, plus the private internal wires. The range runs from none of the setter and',
           '* retractor nodes (each coinciding with a line the circuit carries anyway, Frank\'s saved value) to all of them.',
           '* t-gates: transmission gates as built (PASS; PHAS2 counts 4); compositions count only their cells, not lines passing by.',
           '*   cell             dimensions                               area (wire ticks)  t-gates  function',
           ]
    for name, h, w, off, cols, priv, t, f in rows:
        if name == 'Peres, Frank':
            out.append('*   compositions of the cells above (no subcircuit):')
        a = 4 * sum(cols)
        dims = f'{h} x {w}' + (f' [{off}]' if off else '')
        area = f'{a}' if not priv else f'{a} - {a + priv}'
        out.append(f'*   {name:15s}  {dims:39s}  {area:17s}  {t if t is not None else "-":>7}  {f}')
    return '\n'.join(out)


def cover_best(order, cols, groups, ncyc, tries=3000, seed=1):
    """A start (cycle -1) that shows each group of check inputs as many distinct words as possible within ncyc cycles (random search)."""
    import random
    rnd = random.Random(seed)
    keys = [e for cyc in cycles(order) for e in cyc]
    best, best_init = -1, None
    for _ in range(tries):
        init = {k: rnd.randint(0, 1) for k in keys}
        state, seen = dict(init), [set() for _ in groups]
        for cyc in range(-1, ncyc):
            outs = {}
            for cname, col in cols.items():
                vals = col.nodes({x: state[(cname, x)] for x in col.lanes})
                for k in range(5):
                    for x, v in vals[k].items():
                        outs[(cname, x, k)] = v
            if cyc >= 0:
                for s, grp in zip(seen, groups):
                    s.add(tuple(outs[i] for i in grp))
            state = {e: outs[(*p, 4)] for e, p in prev_map(order).items()}
        score = sum(len(s) for s in seen)
        if score > best:
            best, best_init = score, init
    return best_init


if __name__ == '__main__':
    main()
