from reconstruct import preserved
import io
import unittest
from rmscene.scene_stream import read_tree
from native_sample import build
from reconstruct import combine, lines
from native_trial import single_page


class Reconstruction(unittest.TestCase):
    def setUp(self):
        self.base=single_page(build("A question"))
        self.answer=single_page(build("13"))

    def test_append(self):
        data,idx,_=combine(self.base,self.answer,(100,210,700,300))
        self.assertTrue(preserved(self.base,data))
        self.assertEqual(idx,2)
        old=lines(read_tree(io.BytesIO(self.base)))
        new=lines(read_tree(io.BytesIO(data)))
        self.assertEqual(new[:len(old)],old)
        self.assertEqual(len(new)-len(old),len(lines(read_tree(io.BytesIO(self.answer)))))
        self.assertEqual(min(p.y for l in new[len(old):] for p in l.points),332)

    def test_refuse(self):
        for box in [(100,210,700,230),(100,210,700,1840),(900,210,1000,300),(100,210,110,300)]:
            with self.subTest(box=box), self.assertRaises(ValueError):
                combine(self.base,self.answer,box)

    def test_tail_and_wrapping(self):
        source=single_page(build("A"))
        bottom=max(p.y for l in lines(read_tree(io.BytesIO(source))) for p in l.points)
        answer=single_page(build("another question "*4,width=420))
        merged,_,_=combine(source,answer,(100,190,520,bottom-3))
        original=lines(read_tree(io.BytesIO(source)))
        pts=[p for l in lines(read_tree(io.BytesIO(merged)))[len(original):] for p in l.points]
        self.assertAlmostEqual(min(p.y for p in pts),bottom+32,places=4)
        self.assertLessEqual(max(p.x+702 for p in pts),520)
        with self.assertRaises(ValueError):
            combine(source,answer,(100,190,520,bottom-9))

    def test_one_in_thirteen(self):
        merged,_,_=combine(self.base,self.answer,(100,210,700,300))
        for data in (self.answer,merged):
            stem,foot,_,_=lines(read_tree(io.BytesIO(data)))[-4:]
            tip=min(stem.points,key=lambda p:p.y)
            self.assertEqual([p.y-tip.y for p in stem.points if p.x==tip.x],
                             list(range(0,25,4)))
            self.assertEqual([p.x-tip.x for p in foot.points],[-4,0,4])
            self.assertTrue(all(p.y==tip.y+24 for p in foot.points))


if __name__=="__main__":
    unittest.main()
