"""Offline, synthetic one-page notebook experiment. Requires rmscene==0.8.0."""
from io import BytesIO
import json
from pathlib import Path
import time
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from rmscene.scene_stream import (CrdtId, CrdtSequenceItem, RootTextBlock,
    SceneLineItemBlock, TreeNodeBlock, LwwValue, simple_text_document,
    write_blocks, read_tree, si)
from layout import SAMPLE, layout


def blocks(author, paths):
    layer = CrdtId(0, 11)
    for block in simple_text_document("", author):
        if isinstance(block, RootTextBlock):
            continue
        if isinstance(block, TreeNodeBlock) and block.group.node_id == layer:
            block.group.label = LwwValue(CrdtId(1, 15), "InkBridge")
        yield block
    prev = end = CrdtId(0, 0)
    for number, path in enumerate(paths, 20):
        item = CrdtId(1, number)
        points = [si.Point(x, y, 0, 0, 8, 128) for x, y in path]
        line = si.Line(si.PenColor.BLACK, si.Pen.FINELINER_2, points, 1.0, 0.0)
        yield SceneLineItemBlock(layer, CrdtSequenceItem(item, prev, end, 0, line))
        prev = item


def build(text=SAMPLE, name="IB Native Sample", *, width=None):
    if not __debug__:
        raise RuntimeError("Round-trip checks require Python assertions")
    author = uuid4()
    doc, page = str(uuid4()), str(uuid4())
    if width is None:
        width = 760 if text == SAMPLE else 1180
    box = layout(text, width=width)
    paths = box.at(-box.width/2, 220)
    data = BytesIO()
    write_blocks(data, blocks(author, paths), options={"version": "3.10"})
    stamp = str(time.time_ns() // 1000000)
    meta = dict(visibleName=name, type="DocumentType", parent="",
                pinned=False, createdTime=stamp, lastModified=stamp, lastOpenedPage=0)
    def field(value):
        return dict(timestamp="1:2", value=value)
    entry = dict(id=page, idx=field("ba"), template=field("Blank"))
    content = dict(fileType="notebook", formatVersion=2, pageCount=1, orientation="portrait",
                   coverPageNumber=0, sizeInBytes=str(len(data.getvalue())), tags=[], pageTags=[],
                   cPages=dict(pages=[entry], lastOpened=field(page), original=field(0),
                               uuids=[dict(first=str(author), second=1)]))
    archive = BytesIO()
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        z.writestr(doc+".metadata", json.dumps(meta))
        z.writestr(doc+".content", json.dumps(content))
        z.writestr(f"{doc}/{page}.rm", data.getvalue())
    with ZipFile(archive) as z:
        assert z.testzip() is None and len(z.namelist()) == 3
        c = json.loads(z.read(doc+".content"))
        pid = c["cPages"]["pages"][0]["id"]
        tree = read_tree(BytesIO(z.read(f"{doc}/{pid}.rm")))
        assert tree[CrdtId(0,11)].label.value == "InkBridge"
        lines = list(tree.walk())
        assert 0 < len(lines) == len(paths) <= 1500
        for line, path in zip(lines, paths, strict=True):
            assert line.tool == si.Pen.FINELINER_2
            for point, (x,y) in zip(line.points, path, strict=True):
                assert abs(x-point.x)<0.001 and abs(y-point.y)<0.001
                assert -702 < x < 702 and 0 < y < 1872
    return archive.getvalue()


if __name__ == "__main__":
    start = time.perf_counter()
    result = build()
    output = Path(__file__).with_name("IB-Native-Sample.rmdoc")
    output.write_bytes(result)
    print(len(result), "bytes, 231 paths verified,", round(1000*(time.perf_counter()-start)), "ms")
