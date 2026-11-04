"""Tests for deck_motion: transitions (fade, Morph) and entrance/exit/motion-path animations as raw OOXML."""
from pptx import Presentation
from pptx.util import Inches
from lxml import etree

from deck_motion import NS, Step, animated_spids, build_timing, set_transition

P = "{%s}" % NS["p"]


def _slide_with_shapes(n=3):
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[6])
    shapes = [s.shapes.add_shape(1, Inches(1 + i * 3), Inches(2), Inches(2), Inches(2)) for i in range(n)]
    for sh in shapes:
        sh.text_frame.text = "x"
    return prs, s, shapes


def _xml(elm):
    return etree.tostring(elm, encoding="unicode")


def _children_order(slide_elm):
    """Local names of the slide's direct children, with AlternateContent resolved to what it wraps."""
    out = []
    for ch in slide_elm:
        name = etree.QName(ch).localname
        if name == "AlternateContent":
            name = "transition" if ch.find(".//" + P + "transition") is not None else name
        out.append(name)
    return out


def test_fade_transition_xml():
    _, s, _ = _slide_with_shapes(1)
    set_transition(s._element, "fade", 700)
    x = _xml(s._element)
    assert "<p:fade/>" in x
    assert 'p14:dur="700"' in x


def test_morph_has_fade_fallback():
    _, s, _ = _slide_with_shapes(1)
    set_transition(s._element, "morph", 1000)
    alt = s._element.find("{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent")
    choice = alt.find("{http://schemas.openxmlformats.org/markup-compatibility/2006}Choice")
    assert choice.get("Requires") == "p159"
    assert "morph" in _xml(choice)
    fallback = alt.find("{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback")
    assert "<p:fade/>" in _xml(fallback)


def test_set_transition_replaces_previous():
    _, s, _ = _slide_with_shapes(1)
    set_transition(s._element, "fade", 700)
    set_transition(s._element, "morph", 1000)
    assert _children_order(s._element).count("transition") == 1
    assert "morph" in _xml(s._element)


def test_transition_before_timing_any_call_order():
    _, s, shapes = _slide_with_shapes(1)
    build_timing(s._element, [Step(shapes[0].shape_id)])
    set_transition(s._element, "fade", 700)
    order = _children_order(s._element)
    assert order.index("transition") < order.index("timing")
    assert order[0] == "cSld"


def test_each_click_step_is_its_own_click_group():
    _, s, shapes = _slide_with_shapes(3)
    build_timing(s._element, [Step(sh.shape_id) for sh in shapes])
    main = s._element.find(".//" + P + "cTn[@nodeType='mainSeq']")
    groups = main.find(P + "childTnLst").findall(P + "par")
    assert len(groups) == 3
    for g in groups:
        assert g.find(P + "cTn/" + P + "stCondLst/" + P + "cond").get("delay") == "indefinite"
        assert len(g.findall(".//" + P + "cTn[@nodeType='clickEffect']")) == 1


def test_with_step_joins_previous_click():
    _, s, shapes = _slide_with_shapes(2)
    build_timing(s._element, [Step(shapes[0].shape_id), Step(shapes[1].shape_id, start="with")])
    main = s._element.find(".//" + P + "cTn[@nodeType='mainSeq']")
    assert len(main.find(P + "childTnLst").findall(P + "par")) == 1
    assert len(main.findall(".//" + P + "cTn[@nodeType='withEffect']")) == 1


def test_rise_is_float_in_with_small_offset():
    _, s, shapes = _slide_with_shapes(1)
    build_timing(s._element, [Step(shapes[0].shape_id, effect="rise")])
    x = _xml(s._element)
    assert 'presetID="42"' in x and 'presetClass="entr"' in x
    assert '#ppt_y+.035' in x
    assert 'filter="fade"' in x


def test_fade_effect_preset():
    _, s, shapes = _slide_with_shapes(1)
    build_timing(s._element, [Step(shapes[0].shape_id, effect="fade")])
    x = _xml(s._element)
    assert 'presetID="10"' in x and "ppt_y" not in x


def test_by_paragraph_targets_and_bldP():
    _, s, shapes = _slide_with_shapes(1)
    spid = shapes[0].shape_id
    build_timing(s._element, [Step(spid, para=i) for i in range(3)])
    rngs = s._element.findall(".//" + P + "pRg")
    assert [(r.get("st"), r.get("end")) for r in rngs[::4]] == [("0", "0"), ("1", "1"), ("2", "2")]
    bld = s._element.find(".//" + P + "bldP")
    assert bld.get("spid") == str(spid) and bld.get("build") == "p"


def test_ctn_ids_unique():
    _, s, shapes = _slide_with_shapes(3)
    build_timing(s._element, [Step(sh.shape_id) for sh in shapes])
    ids = [c.get("id") for c in s._element.iter(P + "cTn")]
    assert len(ids) == len(set(ids))


def test_picture_gets_no_bldP():
    import io
    from PIL import Image  # noqa: F401  (pillow ships with python-pptx)
    prs, s, _ = _slide_with_shapes(0)
    buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buf, "PNG")
    pic = s.shapes.add_picture(io.BytesIO(buf.getvalue()), Inches(1), Inches(1))
    build_timing(s._element, [Step(pic.shape_id, effect="fade")])
    assert s._element.find(".//" + P + "bldP") is None
    assert animated_spids(s._element) == {pic.shape_id}


def test_animated_spids():
    _, s, shapes = _slide_with_shapes(3)
    build_timing(s._element, [Step(shapes[0].shape_id), Step(shapes[2].shape_id, para=0)])
    assert animated_spids(s._element) == {shapes[0].shape_id, shapes[2].shape_id}


def test_animated_spids_empty_without_timing():
    _, s, _ = _slide_with_shapes(1)
    assert animated_spids(s._element) == set()


def test_fade_out_is_an_exit_that_hides():
    _, s, shapes = _slide_with_shapes(1)
    build_timing(s._element, [Step(shapes[0].shape_id, effect="fade_out")])
    x = _xml(s._element)
    assert 'presetClass="exit"' in x and 'transition="out"' in x and 'val="hidden"' in x


def test_move_uses_relative_motion_path():
    _, s, shapes = _slide_with_shapes(1)
    build_timing(s._element, [Step(shapes[0].shape_id, effect="move", dx=0.25, dur_ms=800)])
    m = s._element.find(".//" + P + "animMotion")
    assert m.get("path") == "M 0 0 L 0.25 0 E" and m.get("pathEditMode") == "relative"
    assert 'presetClass="path"' in _xml(s._element)


def test_step_delay_and_duration():
    _, s, shapes = _slide_with_shapes(2)
    build_timing(s._element, [Step(shapes[0].shape_id, effect="fade"),
                              Step(shapes[1].shape_id, effect="appear", start="with", delay_ms=800)])
    eff = s._element.findall(".//" + P + "cTn[@presetClass]")
    assert eff[1].find(P + "stCondLst/" + P + "cond").get("delay") == "800"
    assert eff[1].get("presetClass") == "entr"


def test_multiple_effects_on_one_shape_get_distinct_groups():
    _, s, shapes = _slide_with_shapes(1)
    sid = shapes[0].shape_id
    build_timing(s._element, [Step(sid, effect="move", dx=0.2), Step(sid, effect="disappear", start="with", delay_ms=800)])
    grps = [c.get("grpId") for c in s._element.iter(P + "cTn") if c.get("presetClass")]
    assert grps == ["0", "1"]
    blds = sorted(b.get("grpId") for b in s._element.iter(P + "bldP"))
    assert blds == ["0", "1"]


def test_paragraph_and_whole_shape_effects_get_distinct_groups():
    _, s, shapes = _slide_with_shapes(1)
    sid = shapes[0].shape_id
    build_timing(s._element, [Step(sid, para=0), Step(sid)])
    grps = [c.get("grpId") for c in s._element.iter(P + "cTn") if c.get("presetClass")]
    assert grps == ["0", "1"]
