"""Motion as raw OOXML (python-pptx does not write it): slide transitions (fade, Morph) and click-driven
animations (entrances, exits, motion paths) in <p:timing>. Works on the lxml element of a slide, layout or
master (`x._element`). Verified in PowerPoint 365 (macOS): files open without a repair prompt and play.

Rules learned the hard way (see references/gotchas.md):
- Morph goes on the arriving slide and matches shapes with the same `!!name` and type.
- Two effects on one shape need different grpId values, or PowerPoint silently drops one.
- A layout that animates a placeholder by paragraph plays on every slide that uses it; never animate the
  same placeholder again on the slide (it would play twice).
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import count

from lxml import etree
from pptx.oxml import parse_xml

ENTRANCE_MS = 500
RISE_OFFSET = ".035"   # fraction of the slide height an entrance rises (~0.26 in on 16:9)

NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "p14": "http://schemas.microsoft.com/office/powerpoint/2010/main",
    "p159": "http://schemas.microsoft.com/office/powerpoint/2015/09/main",
}
P, A, MC = ("{%s}" % NS[k] for k in ("p", "a", "mc"))

# Children that come before <p:transition> in sld / sldLayout / sldMaster (schema order).
_BEFORE_TRANSITION = ("cSld", "clrMapOvr", "clrMap", "sldLayoutIdLst")


def _local(el) -> str:
    return etree.QName(el).localname


def _is_transition(el) -> bool:
    if el.tag == P + "transition":
        return True
    return el.tag == MC + "AlternateContent" and el.find(".//" + P + "transition") is not None


def _anchor(elm):
    """Last child that must precede the transition."""
    last = None
    for ch in elm:
        if _local(ch) in _BEFORE_TRANSITION:
            last = ch
    return last


# --------------------------------------------------------------------------- transitions
def set_transition(elm, kind: str = "fade", dur_ms: int = 700) -> None:
    """Replace the transition of a slide/layout/master. kind: 'fade' or 'morph' (fade fallback)."""
    for ch in list(elm):
        if _is_transition(ch):
            elm.remove(ch)
    p, p14, mc = NS["p"], NS["p14"], NS["mc"]
    if kind == "morph":
        xml = (f'<mc:AlternateContent xmlns:mc="{mc}"><mc:Choice xmlns:p159="{NS["p159"]}" Requires="p159">'
               f'<p:transition xmlns:p="{p}" xmlns:p14="{p14}" spd="slow" p14:dur="{dur_ms}">'
               f'<p159:morph option="byObject"/></p:transition></mc:Choice>'
               f'<mc:Fallback><p:transition xmlns:p="{p}" spd="slow"><p:fade/></p:transition></mc:Fallback>'
               f'</mc:AlternateContent>')
    elif kind == "fade":
        xml = (f'<mc:AlternateContent xmlns:mc="{mc}"><mc:Choice xmlns:p14="{p14}" Requires="p14">'
               f'<p:transition xmlns:p="{p}" xmlns:p14="{p14}" spd="med" p14:dur="{dur_ms}"><p:fade/>'
               f'</p:transition></mc:Choice><mc:Fallback><p:transition xmlns:p="{p}" spd="med"><p:fade/>'
               f'</p:transition></mc:Fallback></mc:AlternateContent>')
    else:
        raise ValueError(f"unknown transition {kind!r}")
    _anchor(elm).addnext(parse_xml(xml))


# --------------------------------------------------------------------------- animations
@dataclass(frozen=True)
class Step:
    """One effect. start='click' opens a new click; 'with' plays together with the previous step.

    effect: 'rise' (fade + small upward float), 'fade', 'appear' (entrances); 'fade_out', 'disappear' (exits);
    'move' (motion path by dx/dy, fractions of slide width/height). delay_ms is measured from the click.
    """
    spid: int
    para: int | None = None      # paragraph index → animates that paragraph only (build by paragraph)
    effect: str = "rise"
    start: str = "click"
    delay_ms: int = 0
    dur_ms: int = ENTRANCE_MS
    dx: float = 0.0
    dy: float = 0.0


def _tgt(spid: int, para: int | None) -> str:
    if para is None:
        return f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl>'
    return (f'<p:tgtEl><p:spTgt spid="{spid}"><p:txEl><p:pRg st="{para}" end="{para}"/></p:txEl>'
            f'</p:spTgt></p:tgtEl>')


def _visibility(ids, t, value, delay=0) -> str:
    return (f'<p:set><p:cBhvr><p:cTn id="{next(ids)}" dur="1" fill="hold"><p:stCondLst><p:cond delay="{delay}"/>'
            f'</p:stCondLst></p:cTn>{t}<p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>'
            f'</p:cBhvr><p:to><p:strVal val="{value}"/></p:to></p:set>')


_PRESETS = {"rise": (42, "entr"), "fade": (10, "entr"), "appear": (1, "entr"),
            "fade_out": (10, "exit"), "disappear": (1, "exit"), "move": (0, "path")}


def _effect(ids, step: Step, node: str, grp: int = 0) -> str:
    t = _tgt(step.spid, step.para)
    preset, klass = _PRESETS[step.effect]
    d = step.dur_ms
    if step.effect == "appear":
        body = _visibility(ids, t, "visible")
    elif step.effect == "disappear":
        body = _visibility(ids, t, "hidden")
    elif step.effect == "fade_out":
        body = (f'<p:animEffect transition="out" filter="fade"><p:cBhvr><p:cTn id="{next(ids)}" dur="{d}"/>{t}'
                f'</p:cBhvr></p:animEffect>' + _visibility(ids, t, "hidden", delay=d - 1))
    elif step.effect == "move":
        body = (f'<p:animMotion origin="layout" path="M 0 0 L {step.dx:g} {step.dy:g} E" pathEditMode="relative"'
                f' rAng="0" ptsTypes="AA"><p:cBhvr><p:cTn id="{next(ids)}" dur="{d}" fill="hold"/>{t}'
                f'<p:attrNameLst><p:attrName>ppt_x</p:attrName><p:attrName>ppt_y</p:attrName></p:attrNameLst>'
                f'</p:cBhvr><p:rCtr x="0" y="0"/></p:animMotion>')
    else:   # rise / fade
        body = _visibility(ids, t, "visible") + (
            f'<p:animEffect transition="in" filter="fade"><p:cBhvr><p:cTn id="{next(ids)}" dur="{d}"/>'
            f'{t}</p:cBhvr></p:animEffect>')
        if step.effect == "rise":
            def anim(attr, start):
                return (f'<p:anim calcmode="lin" valueType="num"><p:cBhvr><p:cTn id="{next(ids)}" dur="{d}"'
                        f' fill="hold"/>{t}<p:attrNameLst><p:attrName>{attr}</p:attrName></p:attrNameLst></p:cBhvr>'
                        f'<p:tavLst><p:tav tm="0"><p:val><p:strVal val="{start}"/></p:val></p:tav><p:tav tm="100000">'
                        f'<p:val><p:strVal val="#{attr}"/></p:val></p:tav></p:tavLst></p:anim>')
            body += anim("ppt_x", "#ppt_x") + anim("ppt_y", f"#ppt_y+{RISE_OFFSET}")
    ease = ' accel="50000" decel="50000"' if step.effect == "move" else ""
    return (f'<p:par><p:cTn id="{next(ids)}" presetID="{preset}" presetClass="{klass}" presetSubtype="0"{ease}'
            f' fill="hold" grpId="{grp}" nodeType="{node}"><p:stCondLst><p:cond delay="{step.delay_ms}"/></p:stCondLst>'
            f'<p:childTnLst>{body}</p:childTnLst></p:cTn></p:par>')


def _shape_kind(elm, spid: int) -> str | None:
    c = elm.find(f".//{P}cNvPr[@id='{spid}']")
    if c is None:
        return None
    return _local(c.getparent().getparent())   # cNvPr → nvXxPr → shape element (sp, pic, grpSp, ...)


def build_timing(elm, steps: list[Step]) -> None:
    """Replace the element's <p:timing> with an entrance sequence. Each 'click' step starts a new click."""
    for old in elm.findall(P + "timing"):
        elm.remove(old)
    if not steps:
        return
    ids = count(3)
    groups: list[list[Step]] = []
    for st in steps:
        if st.start == "click" or not groups:
            groups.append([st])
        elif st.start == "with":
            groups[-1].append(st)
        else:
            raise ValueError(f"unknown start {st.start!r}")
    grp_of: dict[int, int] = {}       # step index → grpId (distinct per effect on the same shape)
    used: dict[int, int] = {}
    for k, st in enumerate(steps):
        if st.para is not None:
            grp_of[k] = 0             # paragraph builds share the shape's single text build group
            used[st.spid] = max(used.get(st.spid, 0), 1)
        else:
            grp_of[k] = used.get(st.spid, 0)
            used[st.spid] = grp_of[k] + 1
    order = {id(st): k for k, st in enumerate(steps)}
    pars = []
    for g in groups:
        outer, inner = next(ids), next(ids)
        effects = "".join(_effect(ids, st, "clickEffect" if i == 0 else "withEffect", grp_of[order[id(st)]])
                          for i, st in enumerate(g))
        pars.append(f'<p:par><p:cTn id="{outer}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/></p:stCondLst>'
                    f'<p:childTnLst><p:par><p:cTn id="{inner}" fill="hold"><p:stCondLst><p:cond delay="0"/>'
                    f'</p:stCondLst><p:childTnLst>{effects}</p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn>'
                    f'</p:par>')
    bld = []
    for k, st in enumerate(steps):
        if _shape_kind(elm, st.spid) != "sp":
            continue   # pictures/groups need no build entry
        entry = (f'<p:bldP spid="{st.spid}" grpId="{grp_of[k]}" build="p"/>' if st.para is not None
                 else f'<p:bldP spid="{st.spid}" grpId="{grp_of[k]}" animBg="1"/>')
        if entry not in bld:
            bld.append(entry)
    xml = (f'<p:timing xmlns:p="{NS["p"]}"><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never"'
           f' nodeType="tmRoot"><p:childTnLst><p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite"'
           f' nodeType="mainSeq"><p:childTnLst>{"".join(pars)}</p:childTnLst></p:cTn><p:prevCondLst><p:cond'
           f' evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst><p:nextCondLst>'
           f'<p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst></p:seq>'
           f'</p:childTnLst></p:cTn></p:par></p:tnLst>{"<p:bldLst>" + "".join(bld) + "</p:bldLst>" if bld else ""}'
           f'</p:timing>')
    timing = parse_xml(xml)
    trans = next((ch for ch in elm if _is_transition(ch)), None)
    (trans if trans is not None else _anchor(elm)).addnext(timing)


def animated_spids(elm) -> set[int]:
    """Shape ids targeted by any effect in the element's timing."""
    return {int(t.get("spid")) for t in elm.findall(f"{P}timing//{P}spTgt")}
