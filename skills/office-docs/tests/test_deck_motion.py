"""Deck motion: opt-in transitions and one-click-per-item entrances on the components."""
from pathlib import Path

import pytest
from PIL import Image

from deck import Deck
from deck_motion import NS, animated_spids

P = "{%s}" % NS["p"]


def _clicks(slide) -> list[set[int]]:
    """Shape ids revealed by each click, in order."""
    main = slide._element.find(".//" + P + "cTn[@nodeType='mainSeq']")
    if main is None:
        return []
    out = []
    for par in main.find(P + "childTnLst").findall(P + "par"):
        out.append({int(t.get("spid")) for t in par.iter(P + "spTgt")})
    return out


def _has_transition(slide) -> bool:
    return slide._element.find(".//" + P + "transition") is not None


def test_motion_is_off_by_default():
    d = Deck("neutral")
    s, top = d.content_slide("K", "T")
    d.cards_row(s, top, [{"title": "a", "lines": ["x"]}, {"title": "b", "lines": ["y"]}])
    assert not _has_transition(s) and _clicks(s) == []


def test_brand_can_turn_motion_on(make_brand):
    folder = make_brand("moving", '[fonts]\nbody = "Segoe UI"\n[deck]\nmotion = true\n')
    d = Deck(folder)
    assert d.motion is True
    assert _has_transition(d.blank_slide())


def test_motion_puts_a_fade_on_every_slide():
    d = Deck("neutral", motion=True)
    slides = [d.title_slide("K", "T", "S"), d.content_slide("K", "T")[0], d.section_slide("01", "S"),
              d.final_slide("Gracias", "")]
    assert all(_has_transition(s) for s in slides)


def test_cards_enter_one_click_each_with_all_their_shapes():
    d = Deck("neutral", motion=True)
    s, top = d.content_slide("K", "T")
    n0 = len(s.shapes)
    d.cards_row(s, top, [{"title": t, "lines": ["x"]} for t in "abc"])
    clicks = _clicks(s)
    assert len(clicks) == 3
    drawn = {sh.shape_id for sh in list(s.shapes)[n0:]}
    assert set().union(*clicks) == drawn          # every shape of every card is revealed by some click
    assert all(len(c) > 1 for c in clicks)        # card body + text together


def test_bullets_one_click_per_top_level_item():
    d = Deck("neutral", motion=True)
    s, top = d.content_slide("K", "T")
    d.bullets(s, 0.8, top, 11, 3, ["uno", "  detalle", "dos", "tres"])
    clicks = _clicks(s)
    assert len(clicks) == 3
    paras = [sorted({int(r.get("st")) for r in par.iter(P + "pRg")})
             for par in s._element.find(".//" + P + "cTn[@nodeType='mainSeq']").find(P + "childTnLst")]
    assert paras[0] == [0, 1]                     # the sub-bullet enters with its parent


@pytest.mark.parametrize("draw, expected", [
    (lambda d, s, t: d.compare(s, t, "A", ["x"], "B", ["y"]), 2),
    (lambda d, s, t: d.stat_row(s, t, [{"big": "1", "cap": "a"}, {"big": "2", "cap": "b"}]), 2),
    (lambda d, s, t: d.timeline(s, t + 0.4, [{"t": "a", "a": "x"}] * 4), 4),
    (lambda d, s, t: d.numbered_grid(s, t, [("1", "a"), ("2", "b"), ("3", "c")]), 3),
    (lambda d, s, t: d.chain(s, 0.8, t, 11, 1.2, [{"t": "a"}, {"t": "b"}, {"t": "c"}]), 3),
    (lambda d, s, t: d.maprow(s, t, [("A", "x", ""), ("B", "y", "z")]), 2),
])
def test_components_one_click_per_item(draw, expected):
    d = Deck("neutral", motion=True)
    s, top = d.content_slide("K", "T")
    draw(d, s, top)
    assert len(_clicks(s)) == expected


def test_components_on_one_slide_accumulate_in_order():
    d = Deck("neutral", motion=True)
    s, top = d.content_slide("K", "T")
    d.stat_row(s, top, [{"big": "1", "cap": "a"}, {"big": "2", "cap": "b"}])
    d.bullets(s, 0.8, top + 2.7, 11, 1.5, ["uno", "dos"])
    assert len(_clicks(s)) == 4


def test_animate_free_shapes(tmp_path: Path):
    d = Deck("neutral", motion=True)
    s = d.blank_slide()
    a = d.rect(s, 1, 1, 2, 2)
    b = d.text(s, 4, 1, 2, 1, "hola")
    d.animate(s, [a, b])
    assert [c for c in _clicks(s)] == [{a.shape_id}, {b.shape_id}]
    c = d.oval(s, 7, 1, 1, 1)
    d.animate(s, [c], together=True)
    assert len(_clicks(s)) == 3


def test_animate_works_even_with_motion_off():
    d = Deck("neutral")
    s = d.blank_slide()
    a = d.rect(s, 1, 1, 2, 2)
    d.animate(s, [a])
    assert animated_spids(s._element) == {a.shape_id}


def test_saved_deck_reopens(tmp_path: Path):
    from pptx import Presentation
    img = tmp_path / "i.png"
    Image.new("RGB", (40, 30)).save(img)
    d = Deck("neutral", motion=True)
    s, top = d.content_slide("K", "T")
    d.image_row(s, top, [{"path": img, "caption": "a"}, {"path": img}])
    out = tmp_path / "m.pptx"
    d.save(out)
    assert len(_clicks(Presentation(str(out)).slides[0])) == 2


def test_title_slide_with_image_drawn(tmp_path: Path):
    img = tmp_path / "f.png"
    Image.new("RGB", (300, 400)).save(img)
    d = Deck("neutral")
    s = d.title_slide("K", "T", "S", image=img)
    pics = [sh for sh in s.shapes if sh.shape_type == 13]
    assert len(pics) == 1 and pics[0].left > d.W * 0.5 * 914400


def test_title_slide_image_fills_the_layout_picture_placeholder(tmp_path: Path, make_brand):
    from pptx import Presentation
    from pptx.util import Inches
    import sys
    tpl = Presentation()
    layout = tpl.slide_layouts[8]      # "Picture with Caption": title + picture + body
    tpl.save(str(tmp_path / "t.pptx"))
    folder = make_brand("pic", '[fonts]\nbody = "Segoe UI"\n[deck]\ntemplate = "t.pptx"\n'
                               f'[deck.layouts]\ntitle = "{layout.name}"\n')
    (folder / "t.pptx").write_bytes((tmp_path / "t.pptx").read_bytes())
    img = tmp_path / "f.png"
    Image.new("RGB", (300, 400)).save(img)
    s = Deck(folder).title_slide("K", "T", "S", image=img)
    pics = [ph for ph in s.placeholders if "PICTURE" in str(ph.placeholder_format.type)]
    assert len(pics) == 1 and pics[0]._element.find(".//{%s}blip" % NS["a"]) is not None
