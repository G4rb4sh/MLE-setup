"""Deck modules: a progress bar across content slides and a module change animated on the separator."""
from pathlib import Path

import pytest
from pptx import Presentation

from deck import Deck
from deck_anim import print_copy
from deck_motion import NS

P, A = "{%s}" % NS["p"], "{%s}" % NS["a"]


def _morph(slide) -> bool:
    return slide._element.find(".//{%s}morph" % NS["p159"]) is not None


def _texts(slide) -> list[str]:
    return [sh.text_frame.text for sh in slide.shapes if sh.has_text_frame]


def _names(slide) -> dict:
    return {sh.name: sh for sh in slide.shapes if sh.name.startswith("!!")}


def _clicks(slide) -> int:
    main = slide._element.find(".//" + P + "cTn[@nodeType='mainSeq']")
    return 0 if main is None else len(main.find(P + "childTnLst").findall(P + "par"))


@pytest.fixture
def deck() -> Deck:
    d = Deck("neutral", motion=True)
    d.modules(["El Lab", "Cómo trabajamos", "El curso"])
    d.title_slide("CLASE 01", "Intro", "sub")          # 0
    d.section_slide("01", "El Lab")                    # 1
    d.content_slide("K", "Uno")                        # 2
    d.section_slide("02", "Cómo trabajamos")           # 3
    d.content_slide("K", "Dos")                        # 4
    return d


def test_first_separator_shows_only_its_module_and_needs_no_click(deck):
    sep = deck.prs.slides[1]
    assert "01" in _texts(sep) and "El Lab" in _texts(sep)
    assert "Cómo trabajamos" not in _texts(sep) and _clicks(sep) == 0


def test_next_separator_starts_on_the_previous_module_and_one_click_moves_on(deck):
    sep = deck.prs.slides[3]
    assert {"01", "02", "El Lab", "Cómo trabajamos"} <= set(_texts(sep))
    assert _clicks(sep) == 1
    assert sep._element.find(".//" + P + "animMotion") is not None


def test_content_slides_carry_the_progress_bar(deck):
    names = _names(deck.prs.slides[2])
    assert {"!!module-seg-1", "!!module-seg-2", "!!module-seg-3", "!!module-bar-A", "!!module-number-A"} <= set(names)
    assert "!!module-bar-B" in _names(deck.prs.slides[4])          # names alternate between modules


def test_separator_matches_the_slide_before_and_the_slide_after(deck):
    s = deck.prs.slides
    sep = set(_names(s[3]))
    assert {"!!module-bar-A", "!!module-number-A"} <= sep           # morphs in from module 1
    assert {"!!module-bar-B", "!!module-number-B"} <= sep           # morphs out to module 2
    for sl in s:
        names = [sh.name for sh in sl.shapes if sh.name.startswith("!!")]
        assert len(names) == len(set(names))


def test_bar_moves_forward(deck):
    sep = _names(deck.prs.slides[3])
    assert sep["!!module-bar-B"].left > sep["!!module-bar-A"].left


def test_morph_on_separators_and_on_the_slide_after(deck):
    s = deck.prs.slides
    assert [_morph(x) for x in s] == [False, True, True, True, True]


def test_module_number_must_exist(deck):
    with pytest.raises(ValueError):
        deck.section_slide("07", "No existe")


def test_print_copy_keeps_only_the_final_state(deck, tmp_path: Path):
    src, dst = tmp_path / "d.pptx", tmp_path / "p.pptx"
    deck.save(src)
    print_copy(src, dst)
    sep = Presentation(str(dst)).slides[3]
    assert "02" in _texts(sep) and "01" not in _texts(sep) and "El Lab" not in _texts(sep)
    assert sep._element.find(".//" + P + "timing") is None


def test_without_modules_section_slide_is_unchanged():
    d = Deck("neutral", motion=True)
    s = d.section_slide("02", "Algo")
    assert not _names(s) and _clicks(s) == 0


def test_modules_work_with_a_template_brand(tmp_path: Path, make_brand):
    tpl = Presentation()
    tpl.save(str(tmp_path / "t.pptx"))
    folder = make_brand("tpl", '[fonts]\nbody = "Segoe UI"\n[deck]\ntemplate = "t.pptx"\nmotion = true\n'
                               '[deck.layouts]\ncontent = "Title Only"\n')
    (folder / "t.pptx").write_bytes((tmp_path / "t.pptx").read_bytes())
    d = Deck(folder)
    d.modules(["A", "B"])
    d.section_slide("01", "A")
    s, _ = d.content_slide("K", "T")
    assert "!!module-bar-A" in _names(s) and _morph(s)


def test_spanish_blank_layout_is_used(tmp_path: Path, make_brand):
    tpl = Presentation()
    tpl.slide_layouts[6].name = "En blanco"
    tpl.save(str(tmp_path / "t.pptx"))
    folder = make_brand("es", '[fonts]\nbody = "Segoe UI"\n[deck]\ntemplate = "t.pptx"\n')
    (folder / "t.pptx").write_bytes((tmp_path / "t.pptx").read_bytes())
    assert Deck(folder).blank_slide().slide_layout.name == "En blanco"


def test_module_number_sits_on_the_kicker_line_of_a_template(tmp_path: Path, make_brand):
    from deck_check import check_presentation
    tpl = Presentation()
    tpl.save(str(tmp_path / "t.pptx"))
    folder = make_brand("kick", '[fonts]\nbody = "Segoe UI"\n[deck]\ntemplate = "t.pptx"\n'
                                '[deck.layouts]\ncontent = "Title and Content"\n')
    (folder / "t.pptx").write_bytes((tmp_path / "t.pptx").read_bytes())
    d = Deck(folder)
    d.modules(["A"])
    d.section_slide("01", "A")
    s, _ = d.content_slide("K", "T")
    assert not [i for i in check_presentation(d.prs) if i.kind == "overlap"]


def test_module_separator_passes_the_layout_check(deck):
    from deck_check import check_presentation
    assert not [i for i in check_presentation(deck.prs) if i.slide in (2, 4)]


def test_animating_on_a_separator_keeps_the_module_change(deck):
    sep = deck.prs.slides[3]
    deck.animate(sep, [deck.rect(sep, 1, 1, 1, 1)])
    assert _clicks(sep) == 2 and sep._element.find(".//" + P + "animMotion") is not None


def test_image_on_a_module_separator_is_rejected(deck, tmp_path: Path):
    with pytest.raises(ValueError):
        deck.section_slide("03", "El curso", image=tmp_path / "x.png")
