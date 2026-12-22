"""A Hancom equation script as TeX, read by the rules Hancom prints it by.

What sets the script language apart from TeX, each checked on Hancom's own PDF output:
- A term is everything written without a space: `a_1 +2b over 3c` puts 2b over 3c, and `r^n-1` raises the whole n-1.
- A command needs no space after it: `rmP`, `root3`, `over2`, `cosx`, `barAB` and `LEQb` are two tokens each.
- `rm` and `it` switch the font for what follows, a group's end included; braces hold a term together and print nothing.

The token and term rules follow rhwp's `src/renderer/equation` (MIT, github.com/edwardkim/rhwp), which measured them on
Hancom's print. A script this grammar does not cover gives None, and the caller shows it as written.
"""
import re
import unicodedata

from .. import limits

_GREEK = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon phi chi psi "
          "omega vartheta varpi varrho varsigma varphi varepsilon").split()
_GREEK_CAP = "Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega".split()
_GREEK_LATIN = {"Alpha": "A", "Beta": "B", "Epsilon": "E", "Zeta": "Z", "Eta": "H", "Iota": "I", "Kappa": "K", "Mu": "M",
                "Nu": "N", "Omicron": "O", "Rho": "P", "Tau": "T", "Chi": "X"}
_EXACT = {
    **{g: "\\" + g for g in _GREEK}, **{g: "\\" + g for g in _GREEK_CAP}, **_GREEK_LATIN,
    **{g.upper(): "\\" + g for g in _GREEK_CAP}, **{g.upper(): v for g, v in _GREEK_LATIN.items()}, "omicron": "o",
    "larrow": "\\leftarrow", "rarrow": "\\to", "lrarrow": "\\leftrightarrow", "uparrow": "\\uparrow",
    "downarrow": "\\downarrow", "udarrow": "\\updownarrow", "LARROW": "\\Leftarrow", "RARROW": "\\Rightarrow",
    "LRARROW": "\\Leftrightarrow", "UPARROW": "\\Uparrow", "DOWNARROW": "\\Downarrow", "UDARROW": "\\Updownarrow",
    "leftarrow": "\\leftarrow", "rightarrow": "\\to", "Leftarrow": "\\Leftarrow", "Rightarrow": "\\Rightarrow",
    "leftrightarrow": "\\leftrightarrow", "Leftrightarrow": "\\Leftrightarrow", "to": "\\to", "gets": "\\leftarrow",
    "implies": "\\Rightarrow", "iff": "\\Leftrightarrow", "nwarrow": "\\nwarrow", "nearrow": "\\nearrow",
    "swarrow": "\\swarrow", "searrow": "\\searrow", "NWARROW": "\\nwarrow", "NEARROW": "\\nearrow",
    "SWARROW": "\\swarrow", "SEARROW": "\\searrow", "mapsto": "\\mapsto", "hookleft": "\\hookleftarrow",
    "hookright": "\\hookrightarrow", "vert": "|", "Vert": "\\|", "VERT": "\\|", "->": "\\to", "<-": "\\leftarrow",
    "<->": "\\leftrightarrow", "=>": "\\Rightarrow", "+-": "\\pm", "-+": "\\mp", "!=": "\\ne", "<=": "\\le", ">=": "\\ge",
    "==": "\\equiv", "<<": "\\ll", ">>": "\\gg", "<<<": "\\lll", ">>>": "\\ggg",
}
_ANY = {  # by the upper-case name: Hancom takes these in any case
    "INF": "\\infty", "INFTY": "\\infty", "ALEPH": "\\aleph", "HBAR": "\\hbar", "IMATH": "\\imath", "JMATH": "\\jmath",
    "ELL": "\\ell", "LITER": "\\ell", "WP": "\\wp", "IMAG": "\\Im", "IMAGE": "\\Im", "REIMAGE": "\\Re",
    "ANGSTROM": "Å", "MHO": "℧", "OHM": "Ω", "CDOTS": "\\cdots", "LDOTS": "\\ldots", "VDOTS": "\\vdots",
    "DDOTS": "\\ddots", "DOTS": "\\ldots", "TRIANGLE": "\\triangle", "TRIANGLED": "\\triangledown", "ANGLE": "\\angle",
    "MSANGLE": "\\measuredangle", "SANGLE": "\\sphericalangle", "RTANGLE": "⊾", "BOT": "\\perp", "PERP": "\\perp",
    "TOP": "\\top", "LAPLACE": "\\mathcal{L}", "CENTIGRADE": "℃", "FAHRENHEIT": "℉", "DEG": "°", "PRIME": "'",
    "LSLANT": "/", "RSLANT": "\\backslash", "ATT": "@", "HUND": "‰", "THOU": "‱", "WELL": "\\sharp", "BASE": "\\triangle",
    "BENZENE": "⌬", "TIMES": "\\times", "DIV": "\\div", "DIVDE": "\\div", "DIVIDE": "\\div", "PLUSMINUS": "\\pm",
    "MINUSPLUS": "\\mp", "CDOT": "\\cdot", "CIRC": "\\circ", "BULLET": "\\bullet", "AST": "\\ast", "STAR": "\\star",
    "DSUM": "\\boxplus", "NE": "\\ne", "NEQ": "\\ne", "LE": "\\le", "LEQ": "\\le", "GE": "\\ge", "GEQ": "\\ge",
    "LL": "\\ll", "GG": "\\gg", "LLL": "\\lll", "GGG": "\\ggg", "APPROX": "\\approx", "SIM": "\\sim", "SIMEQ": "\\simeq",
    "CONG": "\\cong", "EQUIV": "\\equiv", "ASYMP": "\\asymp", "DOTEQ": "\\doteq", "PROPTO": "\\propto",
    "UNION": "\\cup", "SMALLUNION": "\\cup", "CUP": "\\cup", "INTER": "\\cap", "SMALLINTER": "\\cap", "CAP": "\\cap",
    "SUBSET": "\\subset", "SUPERSET": "\\supset", "SUPSET": "\\supset", "SUBSETEQ": "\\subseteq",
    "SUPSETEQ": "\\supseteq", "SQSUBSET": "\\sqsubset", "SQSUPSET": "\\sqsupset", "SQSUBSETEQ": "\\sqsubseteq",
    "SQSUPSETEQ": "\\sqsupseteq", "IN": "\\in", "NOTIN": "\\notin", "OWNS": "\\ni", "NI": "\\ni", "PREC": "\\prec",
    "SUCC": "\\succ", "FORALL": "\\forall", "EXIST": "\\exists", "EXISTS": "\\exists", "NEXISTS": "\\nexists",
    "LNOT": "\\lnot", "NEG": "\\lnot", "WEDGE": "\\wedge", "LAND": "\\wedge", "VEE": "\\vee", "LOR": "\\vee",
    "XOR": "\\veebar", "PARTIAL": "\\partial", "NABLA": "\\nabla", "EMPTYSET": "\\emptyset", "THEREFORE": "\\therefore",
    "BECAUSE": "\\because", "IDENTICAL": "∷", "VDASH": "\\vdash", "HLEFT": "\\dashv", "MODELS": "\\models",
    "DAGGER": "\\dagger", "DDAGGER": "\\ddagger", "BIGCIRC": "\\bigcirc", "DIAMOND": "\\diamond", "ISO": "⋄",
    "LBRACE": "\\{", "RBRACE": "\\}", "LCEIL": "\\lceil", "RCEIL": "\\rceil", "LFLOOR": "\\lfloor",
    "RFLOOR": "\\rfloor", "LANGLE": "\\langle", "RANGLE": "\\rangle", "SMALLPROD": "\\prod", "SQCUP": "\\sqcup",
    "SQCAP": "\\sqcap", "UPLUS": "\\uplus", "OPLUS": "\\oplus", "OTIMES": "\\otimes", "ODOT": "\\odot",
    "OMINUS": "\\ominus", "ODIV": "\\oslash", "OSLASH": "\\oslash",
}
_BIG = {
    "INT": "\\int", "INTEGRAL": "\\int", "SMALLINT": "\\int", "DINT": "\\iint", "IINT": "\\iint", "TINT": "\\iiint",
    "IIINT": "\\iiint", "OINT": "\\oint", "SMALLOINT": "\\oint", "ODINT": "\\oiint", "OTINT": "\\oiiint",
    "SUM": "\\sum", "SMALLSUM": "\\sum", "PROD": "\\prod", "COPROD": "\\coprod", "SMCOPROD": "\\coprod",
    "AMALG": "\\coprod", "BIGCUP": "\\bigcup", "BIGCAP": "\\bigcap", "BIGSQCUP": "\\bigsqcup", "BIGUPLUS": "\\biguplus",
    "BIGWEDGE": "\\bigwedge", "BIGVEE": "\\bigvee", "BIGOPLUS": "\\bigoplus", "BIGOTIMES": "\\bigotimes",
    "BIGODOT": "\\bigodot",
}
_FUNCS = {f: "\\" + f for f in ("sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh coth log ln lg exp det dim "
                                "ker hom arg gcd max min Pr limsup liminf").split()} | {
    f: f"\\operatorname{{{f}}}" for f in ("lcm", "mod")}
_DECOR = {  # name -> (over one character, over more)
    "HAT": ("\\hat", "\\widehat"), "WIDEHAT": ("\\hat", "\\widehat"), "CHECK": ("\\check", "\\check"),
    "TILDE": ("\\tilde", "\\widetilde"), "WIDETILDE": ("\\tilde", "\\widetilde"), "ACUTE": ("\\acute", "\\acute"),
    "GRAVE": ("\\grave", "\\grave"), "DOT": ("\\dot", "\\dot"), "DDOT": ("\\ddot", "\\ddot"),
    "BAR": ("\\bar", "\\overline"), "OVERLINE": ("\\bar", "\\overline"), "VEC": ("\\vec", "\\overrightarrow"),
    "OVERRIGHTARROW": ("\\vec", "\\overrightarrow"), "OVERLEFTARROW": ("\\overleftarrow", "\\overleftarrow"),
    "DYAD": ("\\overleftrightarrow", "\\overleftrightarrow"), "UNDER": ("\\underline", "\\underline"),
    "UNDERLINE": ("\\underline", "\\underline"), "ARCH": ("\\overset{\\frown}", "\\overset{\\frown}"),
    "BOX": ("\\boxed", "\\boxed"),
}
_ARRAYS = {"MATRIX": "matrix", "PMATRIX": "pmatrix", "BMATRIX": "bmatrix", "DMATRIX": "vmatrix", "CASES": "cases",
           "EQALIGN": "aligned", "PILE": "matrix", "LPILE": "array}{l", "RPILE": "array}{r"}
_COLS = ("COL", "LCOL", "RCOL")
_STRUCT = frozenset("OVER ATOP CHOOSE SQRT ROOT LEFT RIGHT SUP SUB LSUP LSUB FROM BIGG COLOR BINOM REL BUILDREL "
                    "LONGDIV LADDER SLADDER NOT RM IT BOLD LIM".split()) | set(_ARRAYS) | set(_COLS)
_INFIX = frozenset(("OVER", "ATOP", "CHOOSE"))
_BREAK = _INFIX | {"RIGHT", "SUP", "SUB", "LSUP", "LSUB", "RM", "IT"}  # a term ends before these
_GLUED = tuple(sorted(("sinh cosh tanh coth sin cos tan sec csc cot min overrightarrow overleftarrow widehat widetilde "
                       "overline underline bar vec dyad hat tilde dot ddot acute grave check leq geq neq triangle angle "
                       "cap cup cdots ldots vdots ddots log ln").split(), key=len, reverse=True))
_PREFIXES = tuple(sorted({k for k in (*_GREEK, *_GREEK_CAP, *(g.upper() for g in _GREEK_CAP)) if len(k) > 1},
                         key=len, reverse=True))
_FRONT = re.compile(r"(OVERLINE|overline|UNDERLINE|underline|OVER|over|UNDER|under|ATOP|atop)|"
                    r"((?i:rm|it|bold)|times|sim|TIMES|SIM)(?=[A-Za-z0-9])|(root|sqrt|ROOT|SQRT)(?=[A-Za-z0-9])|"
                    r"(GEQ|LEQ|NEQ|GE|LE|NE|geq|leq|neq|ge|le|ne|(?i:cdot))(?=[0-9])|(prime|PRIME)(?=[A-Za-z0-9])|((?i:[lr]?col))(?=[A-Za-z0-9])(?!(?i:or))")
_CJK = r"\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3\u3400-\u4dbf\u4e00-\u9fff"
_TOKEN = re.compile(r'(\s*)("[^"]*"?|<<<|>>>|<->|->|<-|<=|>=|=>|==|!=|\+-|-\+|<<|>>|\\\\|\\[A-Za-z]+|[A-Za-z][A-Za-z0-9]{0,63}|'
                    rf"[0-9]+(?:\.[0-9]+)?|[{_CJK}]+|\S)")
_DELIMS = {"(": "(", ")": ")", "[": "[", "]": "]", "|": "|", "{": "\\{", "}": "\\}", ".": "."}
_DELIM_WORDS = {k: _ANY[k] for k in ("LBRACE", "RBRACE", "LCEIL", "RCEIL", "LFLOOR", "RFLOOR", "LANGLE", "RANGLE")} | {
    "VERT": "|"}
_PUA = {"\ue04d": "|"}
_DEPTH = 4 * limits.TEX_DEPTH  # a level of braces enters a group, a term, a unit and an atom
_CLOSERS = frozenset((None, "}", "#", "&"))
_CONTROL = re.compile(r"\\[A-Za-z]+$")
_ROMAN = re.compile(r"[a-z]{2}|[A-Z][a-z]")


class _Fail(Exception):
    pass


def _known(word):
    up = word.upper()
    return word in _EXACT or up in _ANY or up in _BIG or word in _FUNCS or word.lower() in _FUNCS or up in _DECOR \
        or up in _STRUCT


def _split(word):
    """The command at the front of a run of letters and digits, as Hancom cuts it, else the whole run."""
    m = _FRONT.match(word)
    if m:
        return m[0]
    if len(word) < 3 or _known(word):
        return word
    for name in _GLUED:
        if len(name) < len(word) and word[:len(name)].lower() == name:
            return word[:len(name)]
    return next((p for p in _PREFIXES if len(p) < len(word) and word.startswith(p)), word)


def _tokens(script):
    """(text, its upper-case name when it is a word else None, whether a space came before it), ending in a None."""
    out, at = [], 0
    while m := _TOKEN.match(script, at):
        t, word, at = m[2], None, m.end()
        if t[0].isascii() and t[0].isalpha():
            t = _split(t)
            word, at = t.upper(), m.start(2) + len(t)
        out.append(("#" if t == "\\\\" else _PUA.get(t, t), word, bool(m[1])))
    out.append((None, None, True))
    return _paired(out)


def _paired(toks):
    """The tokens without a } nothing opened and without a RIGHT that has no LEFT inside the same braces. Hancom skips both,
    prints the bracket RIGHT names, and starts a new term after the }."""
    out, lefts, new = [], [0], False
    for k, (t, w, space) in enumerate(toks):
        if t in ("{", "}") and out and out[-1][1] in ("LEFT", "RIGHT") and toks[k - 1][1] == out[-1][1]:
            out.append((t, w, space))  # the bracket itself, not a group
            continue
        if t == "}" and len(lefts) == 1:
            new = True
            continue
        if w == "RIGHT" and not lefts[-1]:
            new = new or space
            continue
        if t == "." and k and toks[k - 1][1] == "RIGHT" and (not out or out[-1][1] != "RIGHT"):
            continue
        if t == "{":
            lefts.append(0)
        elif t == "}":
            lefts.pop()
        lefts[-1] += (w == "LEFT") - (w == "RIGHT")
        out.append((t, w, space or new))
        new = False
    return out


class _U:
    """One unit of a term: its TeX, whether a space goes before it, what its braces held, its kind."""
    __slots__ = ("tex", "space", "inner", "kind")

    def __init__(self, tex, space=False, inner=None, kind=""):
        self.tex, self.space, self.inner, self.kind = tex, space, inner, kind


def _wrap(s):
    return s if len(s) == 1 and s.isalnum() else "{" + s + "}"


def _trim(s):
    """s without the spaces at its ends, `\\ ` among them: a cut one would leave a lone backslash."""
    a, b = 0, len(s)
    while a < b and (s[a] == " " or s.startswith("\\ ", a)):
        a += 1 + (s[a] == "\\")
    while b > a and s[b - 1] == " ":
        b -= 1 + (b - 2 >= a and s[b - 2] == "\\")
    return s[a:b]


def _more(old, new):
    """A script with what a second one after a thin space adds to it, a command kept apart from a letter."""
    return new if old is None else old + " " * bool(_CONTROL.search(old) and new[:1].isalpha()) + new


def _join(units):
    out = []
    for u in units:
        s = u.tex if u.inner is None else u.inner
        if not s:
            continue
        if out and out[-1][-1:] != " " and (u.space or (s[0].isalpha() and _CONTROL.search(out[-1]))):
            out.append(" ")
        out.append(s)
    return _trim("".join(out))


def _bare(units):
    """A term's TeX as the content of braces: a lone group gives what it held."""
    return units[0].inner if len(units) == 1 and units[0].inner is not None else _join(units)


class _Eq:
    def __init__(self, script):
        self.toks = _tokens(script)
        self.i, self.depth, self.roman = 0, 0, False
        self.close, stack = {}, []
        for k, (t, _, _) in enumerate(self.toks):
            if t == "(":
                stack.append(k)
            elif t == ")" and stack:
                self.close[stack.pop()] = k

    @property
    def text(self):
        return self.toks[self.i][0]

    @property
    def word(self):
        return self.toks[self.i][1]

    @property
    def space(self):
        return self.toks[self.i][2]

    def run(self):
        out = self.row(frozenset((None,)))
        if self.text is not None:
            raise _Fail
        return out

    def deeper(self):
        self.depth += 1
        if self.depth > _DEPTH:
            raise _Fail

    def row(self, stops, limit=None):
        """Terms up to a stop, with over, atop and choose joining the term before them and the term after."""
        terms, chain = [], 0
        while self.text not in stops and not (self.word and self.word in stops) and (limit is None or self.i < limit):
            if self.text is None or self.text == "}" or self.word == "RIGHT":
                raise _Fail
            if self.word in _INFIX:
                which = self.word
                self.i += 1
                chain += 1
                if not terms or chain > _DEPTH:
                    raise _Fail
                top, space = terms.pop()
                low = _bare(self.term(limit))
                top = _bare(top)
                tex = {"OVER": f"\\frac{{{top}}}{{{low}}}", "CHOOSE": f"\\binom{{{top}}}{{{low}}}",
                       "ATOP": f"{{{top} \\atop {low}}}"}[which]
                terms.append(([_U(tex)], space))
                continue
            space, chain = self.space, 0
            terms.append((self.term(limit), space))
        units = []
        for term, space in terms:
            if term:
                term[0].space = space
                units += term
        return _join(units)

    def term(self, limit=None):
        """The units written without a space between them; a braced group is a term by itself."""
        self.deeper()
        out = self._term(limit)
        self.depth -= 1
        return out

    def _term(self, limit):
        if self.text in _CLOSERS or self.word in _INFIX or self.word == "RIGHT":
            raise _Fail
        group = self.text == "{"
        if self.word in ("RM", "IT"):
            self.roman = self.word == "RM"
            self.i += 1
            return [self.scripts(_U(""))] if self.text in ("_", "^") else []
        units = [self.unit()]
        while not group and self.text is not None and not self.space and (limit is None or self.i < limit) \
                and self.text not in ("{", "}", "`", "#", "&") and self.word not in _BREAK:
            units.append(self.unit())
        while self.word in ("SUP", "SUB", "LSUP", "LSUB"):
            which = self.word
            self.i += 1
            if self.text in _CLOSERS or self.word in _BREAK:
                raise _Fail
            arg = _wrap(self.group() if self.text == "{" else _bare(self.term(limit)))
            body = _join(units)
            mark = "^" if which.endswith("SUP") else "_"
            if which[0] == "L":
                units = [_U(f"{{}}{mark}{arg}{body}")]
            else:
                units = [_U((body if len(units) == 1 else "{" + body + "}") + mark + arg)]
        return units

    def argument(self):
        """What a root or an accent covers: the next term, past a font switch."""
        while self.word in ("RM", "IT"):
            self.roman = self.word == "RM"
            self.i += 1
        return _bare(self.term())

    def group(self):
        self.i += 1
        self.deeper()
        out = self.row(frozenset(("}", None)))
        self.depth -= 1
        self.i += self.text is not None
        return out

    def unit(self):
        self.deeper()
        out = self.scripts(self.atom())
        self.depth -= 1
        return out

    def scripts(self, u):
        """u with the _ and ^ after it; a thin space between them does not part them."""
        sub = sup = None
        while True:
            thin = self.text == "`"
            k = self.i + (self.text == "`" and self.toks[self.i + 1][0] in ("_", "^"))
            t, w = self.toks[k][:2]
            low = t == "_" or (w == "FROM" and u.kind == "big")
            high = t == "^" or (t == "to" and u.kind == "big")
            if not (low or high) or not thin and (sub if low else sup) is not None:
                break
            self.i = k + 1
            if self.text in _CLOSERS or self.text in ("_", "^", ")", "]", "~", "`") or self.word in _INFIX | {"RIGHT"}:
                raise _Fail
            arg = self.group() if self.text == "{" else self.span("^" if low else "_", sup if low else sub)
            if low:
                sub = _more(sub, arg)  # `A_W`_P` prints W and P in one subscript
            else:
                sup = _more(sup, arg)
        if sub is None and sup is None:
            return u
        base = _trim(u.inner if u.inner is not None and len(u.inner) == 1 else u.tex) or "{}"
        if "^" in base[1:] and sup is not None and base[-1] != "}":
            base = "{" + base + "}"
        return _U(base + ("" if sub is None else "_" + _wrap(sub)) + ("" if sup is None else "^" + _wrap(sup)),
                  u.space, None, u.kind)

    def span(self, other, taken):
        """An argument without braces: all that is written on without a space, up to the opposite script."""
        self.deeper()
        items = []
        while self.text is not None and self.text not in ("}", "]", ")", "~", "`", "#", "&") \
                and not (items and (self.space or self.text == "{")) and self.word not in _INFIX | {"RIGHT"} \
                and not (self.text == other and taken is None):
            if self.text in ("_", "^"):
                items[-1] = self.scripts(items[-1])
            elif self.text == "(" and self.i in self.close:
                items.append(self.parens())
            else:
                items.append(self.atom())
        self.depth -= 1
        return _join(items)

    def parens(self):
        """( ... ) as one unit, spaces and all."""
        close = self.close[self.i]
        self.i += 1
        self.deeper()
        body = self.row(frozenset((None,)), close)
        self.depth -= 1
        if self.i != close:
            raise _Fail
        self.i += 1
        return _U(f"({body})")

    def atom(self):
        self.deeper()
        out = self._atom()
        self.depth -= 1
        return out

    def _atom(self):
        t, w, _ = self.toks[self.i]
        if t is None or t in ("}", "#", "&"):
            raise _Fail
        if t == "{":
            inner = self.group()
            return _U("{" + inner + "}" if inner else "", inner=inner)
        if t in ("_", "^"):
            return _U("")
        if t == "(" and self.i in self.close:
            after = self.close[self.i] + 1
            after += self.toks[after][0] == "`"
            if self.toks[after][0] in ("_", "^") or self.toks[after][1] in ("SUP", "SUB", "LSUP", "LSUB"):
                return self.parens()
        self.i += 1
        return self.command(t, w) if w else self.sign(t)

    def command(self, t, w):
        if w in ("SQRT", "ROOT"):
            return self.root()
        if w == "LEFT":
            return self.left()
        if w in _ARRAYS:
            return _U(self.array(w))
        if w in ("LIM",) and t in ("lim", "Lim"):
            return _U("\\lim", kind="big")
        if w == "BOLD":
            return _U(f"\\mathbf{{{self.argument()}}}")
        if w in ("RM", "IT"):
            self.roman = w == "RM"
            return _U("")
        if w == "BIGG":
            return self.atom()
        if w == "BINOM":
            return _U(f"\\binom{{{self.argument()}}}{{{self.argument()}}}")
        if w == "NOT":
            return _U("\\not " + self.atom().tex)
        if w in _DECOR:
            body = self.argument()
            one = len(body) == 1 or re.fullmatch(r"\\[A-Za-z]+", body)
            return _U(f"{_DECOR[w][not one]}{{{body}}}")
        if t in _EXACT:
            return _U(_EXACT[t])
        if w in _BIG:
            return _U(_BIG[w], kind="big")
        if w in _ANY:
            return _U(_ANY[w])
        if t in _FUNCS:
            return _U(_FUNCS[t])
        if w in _STRUCT:
            raise _Fail
        return _U(f"\\mathrm{{{t}}}" if self.roman and _ROMAN.search(t) else t)

    def sign(self, t):
        if t in _EXACT:
            return _U(_EXACT[t])
        if t == "~":
            return _U("\\ ")
        if t == "`":
            return _U(" ")
        if t[0] == '"' and len(t) > 1:
            body = t[1:].rstrip('"')
            if re.search(r"[\\^~]", body):
                raise _Fail
            body = re.sub(r"([{}$&#_%])", r"\\\1", body)
            return _U(f"\\text{{{body}}}" if body.strip() else " ")
        if t[0] == "\\" and len(t) > 1:
            return _U(f"\\mathrm{{{t[1:]}}}")
        if t in ("%", "$"):
            return _U("\\" + t)
        if t[0].isdigit() or t in "+-=<>()[]|,.;:!?*/@'":
            return _U(t)
        if re.fullmatch(f"[{_CJK}]+", t):
            return _U(f"\\text{{{t}}}")
        if len(t) == 1 and not t.isascii() and unicodedata.category(t)[0] in "LNSP":
            return _U(t)
        raise _Fail

    def root(self):
        """sqrt x, and root n of x; `(n) of` keeps its parentheses, as Hancom prints them."""
        self.deeper()
        at = self.i
        k = self.close.get(at, -1) + 1 if self.text == "(" else 0
        if self.text == "{":
            depth = 0
            for k in range(at, len(self.toks)):
                depth += (self.toks[k][0] == "{") - (self.toks[k][0] == "}")
                if not depth:
                    break
            k += 1
        elif self.text != "(":
            k = at + 1
        index = None
        if 0 < k < len(self.toks) and self.toks[k][1] == "OF":
            index = self.group() if self.text == "{" else (self.parens() if self.text == "(" else self.atom()).tex
            self.i = k + 1
        body = self.argument()
        self.depth -= 1
        return _U(f"\\sqrt{{{body}}}" if index is None else f"\\sqrt[{index}]{{{body}}}")

    def delim(self):
        t, w, _ = self.toks[self.i]
        out = _DELIMS.get(t) or _DELIM_WORDS.get(w)
        if out is None:
            return "."
        self.i += 1
        return out

    def left(self):
        self.deeper()
        a = self.delim()
        body = self.row(frozenset(("RIGHT", "}", None)))
        self.depth -= 1
        if self.word != "RIGHT":  # Hancom prints the bracket and what follows it
            return _U("" if a == "." else a + body)
        self.i += 1
        b = self.delim()
        if a == b == ".":
            return _U(body)
        tall = re.search(r"\\(?:frac|sum|int|prod|begin|binom|bigcup|bigcap|lim)|\\atop", body)
        if a + b in ("()", "[]", "||", "\\{\\}") and not tall:
            return _U(f"{a}{body}{b}")
        return _U(f"\\left{a} {body} \\right{b}")

    def array(self, name):
        if self.text != "{":
            raise _Fail
        self.i += 1
        self.deeper()
        if self.word in _COLS and name.endswith("MATRIX"):
            cols = []
            while self.word in _COLS:
                self.i += 1
                cols.append([r[0] for r in self.cells(1)])
            if self.text != "}":
                raise _Fail
            self.i += 1
            rows = [[c[k] if k < len(c) else "" for c in cols] for k in range(max(map(len, cols)))]
        else:
            self.i -= 1
            rows = self.cells(1 if name.endswith("PILE") else 20)
        self.depth -= 1
        if name in ("CASES", "EQALIGN"):
            rows = [[r[0], " ".join(c for c in r[1:] if c)] if any(r[1:]) else r[:1] for r in rows]
        if not any(map(any, rows)):
            return ""
        if name.endswith("PILE") and len(rows) == 1:
            return rows[0][0]
        env = _ARRAYS[name]
        return f"\\begin{{{env}}}" + " \\\\ ".join(" & ".join(r) for r in rows) + f"\\end{{{env.split('}')[0]}}}"

    def cells(self, most):
        """{ a & b # c & d } as rows of cells."""
        if self.text != "{":
            raise _Fail
        self.i += 1
        rows = [[]]
        while True:
            rows[-1].append(self.row(frozenset(("}", "&", "#", None))))
            t = self.text
            self.i += t is not None
            if t in ("}", None):
                break
            if t == "#":
                rows.append([])
            elif len(rows[-1]) >= most:
                raise _Fail
        return rows


_MERGE = (
    (re.compile(r"\\text\{([^{}]*)\}( ?)\\text\{"), r"\\text{\1\2"),
    (re.compile(r"(?:\\ ){2,}"), lambda m: "\\ "),
    (re.compile(r" {2,}"), lambda m: " "),
)


def tex(script: str):
    """A Hancom equation script as TeX; "" for an empty one; None when any part of it is not covered."""
    eq = _Eq(script or "")
    if eq.text is None:
        return ""
    try:
        out = eq.run()
    except (_Fail, IndexError, RecursionError):
        return None
    for pattern, by in _MERGE:
        out = pattern.sub(by, out)
    return _trim(out)
