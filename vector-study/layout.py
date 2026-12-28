"""Offline monoline layout. Units are nominal portrait screen pixels."""
from dataclasses import dataclass
from math import ceil, dist
from pathlib import Path
import re
from glyphs import GLYPHS

# Each pair of digits is a point. Spaces lift the pen.
FONT = {**GLYPHS,
    'A':'062046 1434', 'B':'06003041423303 3344453606',
    'C':'4130100105163645', 'D':'06002041452606', 'F':'060040 0333',
    'G':'41301001051636454323', 'J':'0040 30351605',
    'K':'0006 4004 1346', 'M':'0600234046', 'N':'06004640',
    'Q':'103041453616050110 3346', 'R':'06003041423303 2346',
    'U':'000516364540', 'V':'002640', 'Z':'00400646',
    'a':'4246 4332120305163645', 'b':'0006 0312324345361605',
    'c':'4332120305163645', 'd':'4046 4332120305163645',
    'e':'04444332120305163645', 'f':'4130201116 0333',
    'g':'4247381807 4332120305163645', 'h':'0006 0312324346',
    'i':'2021 2226', 'j':'3031 32371808', 'k':'0006 4205 2346',
    'l':'101526', 'm':'0602 03122326 23324346', 'n':'0602 0312324346',
    'o':'123243453616050312', 'p':'0802 0312324345361605',
    'q':'4248 4332120305163645', 'r':'0602 03123243',
    's':'43321203041434453606', 't':'20253645 0242',
    'u':'0205163645 4246', 'v':'022642', 'w':'0216233642',
    'x':'0246 4206', 'y':'0226 421808', 'z':'02420646',
    '0':'103041453616050110', '1':'021120212223242526 162636', '3':'003041422344453606 1323',
    '4':'36300444', '5':'4000033344453606', '6':'403010010516364544331304',
    '7':'004016', '8':'103041423313020110 1304051636454433',
    '9':'453606 454130100102133342', '+':'0343 2125', '-':'0343',
    '±':'0242 2024 0545', '×':'0145 4105', '/':'4006',
    '(':'30111536', ')':'10313516', ',':'252617', ':':'2223 2526',
    '?':'01103041422324 2526', '!':'2024 2526', "'":'2022',
    '<':'400346', '>':'004306', '[':'30101636', ']':'10303616',
    '*':'0145 4105 2026', '%':'4006 0010120200 3444463634',
}
class Unsupported(ValueError):
    """Use the existing image renderer for the entire reply."""


@dataclass
class Box:
    width: float
    above: float
    below: float
    paths: list

    def at(self, x, baseline):
        return [[(x+a,baseline+b) for a,b in p] for p in self.paths]


def row(boxes):
    if not boxes:
        raise Unsupported('empty expression')
    width = 0
    paths = []
    for box in boxes:
        paths.extend(box.at(width,0))
        width += box.width
    return Box(width,max(b.above for b in boxes),max(b.below for b in boxes),paths)


def glyph(c,s):
    if c in ('²', '³'):
        small = glyph('2' if c == '²' else '3', s*.65)
        return Box(small.width,small.above+5*s,0,small.at(0,-5*s))
    if c not in FONT:
        raise Unsupported(f'unsupported character {c!r}')
    paths = [[(int(x)*s,(int(y)-6)*s) for x,y in zip(p[::2],p[1::2])]
             for p in FONT[c].split()]
    return Box((4 if c in 'il.,:!' else 6)*s,6*s,2*s if c in 'gjpqy' else 0,paths)


def fraction(a,b,s):
    w = max(a.width,b.width)+2*s
    mid = -3*s
    top = mid-2*s-a.below
    bottom = mid+2*s+b.above
    return Box(w+s,a.above-top,bottom+b.below,
               a.at((w-a.width)/2,top)+[[(0,mid),(w,mid)]]+b.at((w-b.width)/2,bottom))


def radical(b,s):
    h = b.above+1.5*s
    hook = [(0,-2*s),(s,-2.5*s),(2*s,b.below),(4*s,-h),(5*s+b.width,-h)]
    return Box(6*s+b.width,h,b.below,[hook]+b.at(5*s,0))


def math_box(source,s):
    source = re.sub(r'\s+','',source)
    pos = 0

    def atom(size,depth):
        nonlocal pos
        if depth>16 or pos>=len(source):
            raise Unsupported('invalid math argument')
        c = source[pos]
        pos += 1
        if c=='{':
            result = sequence(size,depth+1)
            if source[pos:pos+1]!='}':
                raise Unsupported('missing brace')
            pos += 1
            return result
        if c=='\\':
            name = re.match('[a-zA-Z]+',source[pos:])
            if not name:
                raise Unsupported('expected math command')
            cmd = name.group()
            pos += len(cmd)
            if cmd=='frac':
                return fraction(atom(size,depth+1),atom(size,depth+1),size)
            if cmd=='sqrt':
                return radical(atom(size,depth+1),size)
            c = {'pm':'±','times':'×'}.get(cmd,'')
        return glyph(c,size)

    def sequence(size,depth):
        nonlocal pos
        items = []
        while pos<len(source) and source[pos]!='}':
            base = atom(size,depth)
            if source[pos:pos+1]=='^':
                pos += 1
                power = atom(size*.65,depth+1)
                shift = -base.above+size
                base = Box(base.width+power.width,power.above-shift,
                           max(base.below,shift+power.below),
                           base.paths+power.at(base.width,shift))
            items.append(base)
        return row(items)

    result = sequence(s,0)
    if pos!=len(source):
        raise Unsupported('unexpected brace')
    return result


def parabola(s):
    # Explicit example diagram for y = x^2 - 4.
    curve = [(s*(24+i/3),-s*((i/12)**2+2)) for i in range(-60,61)]
    return Box(48*s,29*s,0,[[(0,-6*s),(48*s,-6*s)],[(24*s,0),(24*s,-29*s)],curve])


def layout(text,width=760,height=1400,s=4):
    if min(width,height,s)<=0 or len(text)>12000:
        raise Unsupported('invalid layout dimensions or input length')
    text = re.sub(r'\\\[(.*?)\\\]',r'$$\1$$',text,flags=re.S)
    text = re.sub(r'\\\((.*?)\\\)',r'$\1$',text)
    paths, line = [], []
    y = 2*s
    limit = width-4*s

    def flush(center=False):
        nonlocal y
        if not line:
            return
        box = row(line)
        if box.width>limit or y+box.above+box.below+2*s>height:
            raise Unsupported('reply exceeds available space')
        x = (width-box.width)/2 if center else 2*s
        paths.extend(box.at(x,y+box.above))
        y += box.above+box.below+4*s
        line.clear()

    pending = []

    def finish_word():
        if not pending:
            return
        word = row(pending)
        pending.clear()
        if line and sum(b.width for b in line)+3*s+word.width>limit:
            flush()
        if line:
            line.append(Box(3*s,0,0,[]))
        line.append(word)

    for block in re.split(r'(\$\$.*?\$\$|\$[^$\n]+\$|\n\s*\n)',text,flags=re.S):
        if not block:
            continue
        if block.startswith('$$') or block.strip()=='[parabola]':
            finish_word()
            flush()
            line.append(parabola(s) if block.strip()=='[parabola]' else math_box(block[2:-2],s*1.25))
            flush(True)
        elif block.count('\n')>=2 and not block.strip():
            finish_word()
            flush()
            y += 2*s
        elif block.startswith('$') and block.endswith('$') and len(block)>2:
            pending.append(math_box(block[1:-1],s))
        else:
            for c in block:
                if c.isspace():
                    finish_word()
                else:
                    pending.append(glyph(c,s))
    finish_word()
    flush()
    if not paths or any(not (0<x<width and 0<py<height) for p in paths for x,py in p):
        raise Unsupported('empty or out of bounds')
    return Box(width,y-2*s,0,paths)


def svg(box):
    body = ''.join('<polyline points="'+' '.join(f'{x:.2f},{y:.2f}' for x,y in p)+'"/>'
                   for p in box.paths)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{box.width}" height="{ceil(box.above)}">'
            '<rect width="100%" height="100%" fill="white"/>'
            '<g fill="none" stroke="#111" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            +body+'</g></svg>')


SAMPLE = r"""The roots of a quadratic equation can be found with this formula:

$$x=\frac{-b\pm\sqrt{b^2-4ac}}{2a}$$

For $y=x^2-4$ the graph crosses the horizontal axis at two points.

[parabola]

The roots are -2 and 2."""


if __name__=='__main__':
    from time import perf_counter
    start = perf_counter()
    box = layout(SAMPLE)
    ms = 1000*(perf_counter()-start)
    Path(__file__).with_name('mixed-reply.svg').write_text(svg(box),encoding='ascii')
    n = len(box.paths)
    frames = n+sum(ceil(dist(a,b)*11.2/14) for p in box.paths for a,b in zip(p,p[1:]))
    print(f'{ms:.2f} ms layout, {n} strokes, ~{frames} contact samples, requested sleeps {(frames+n)*.0005+n*.012:.2f} s')
