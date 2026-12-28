import string
import unittest
from xml.etree import ElementTree
from layout import FONT, SAMPLE, Unsupported, layout, math_box, svg


class LayoutTests(unittest.TestCase):
    def test_font(self):
        for c in string.ascii_letters+string.digits:
            self.assertIn(c,FONT)
        for code in FONT.values():
            for path in code.split():
                self.assertGreaterEqual(len(path),4)
                self.assertEqual(len(path)%2,0)

    def test_wrap(self):
        self.assertEqual(layout('aa aa',124).above,40)
        self.assertEqual(layout('aa aa',123).above,80)
        self.assertGreater(layout('aa\n\naa').above,80)

    def test_inline(self):
        self.assertEqual(layout('a$x$.').paths,layout('ax.').paths)

    def test_renderer_delimiters(self):
        self.assertEqual(layout(r'\[x^2\]').paths,layout('$$x^2$$').paths)
        self.assertEqual(layout(r'a \(x\)').paths,layout('a $x$').paths)
        with self.assertRaises(Unsupported):
            layout(r'\)x\(')

    def test_fraction(self):
        a,bar,b=math_box(r'\frac{l}{l}',4).paths
        self.assertLess(max(y for x,y in a),bar[0][1])
        self.assertGreater(min(y for x,y in b),bar[0][1])

    def test_power_and_radical(self):
        b=math_box(r'\sqrt{x^2}',4)
        self.assertLess(b.paths[0][-1][1], min(y for p in b.paths[1:] for x,y in p))

    def test_reject(self):
        for text in ('', '$x', '$x^$', '$x}$', r'$\sqrt{}$', r'$\frac{1}$',
                     r'$\unknown$', '$x^^2$', 'a'*50, '$'+ '{'*18+'x'+'}'*18+'$'):
            with self.subTest(text=text), self.assertRaises(Unsupported):
                layout(text)
        with self.assertRaises(Unsupported):
            layout(SAMPLE,height=100)

    def test_preview(self):
        reply=layout(SAMPLE)
        root=ElementTree.fromstring(svg(reply))
        self.assertEqual(len(root[1]),len(reply.paths))
        self.assertTrue(all(0<x<reply.width and 0<y<reply.above
                            for p in reply.paths for x,y in p))

if __name__=='__main__':
    unittest.main()
