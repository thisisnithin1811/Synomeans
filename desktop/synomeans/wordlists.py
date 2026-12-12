"""Everyday English words that never need explaining."""
import re

COMMON = set("""
a able about above across act add added after again against age ago agree all allowed almost alone along
already also although always am among an and another answer any anybody anyone anything appear appeared are
area around as ask asked asks at away back bad be became because become been before began begin begins behind
being believe believed below best better between big bit black blue body book both bought boy bring brother
brought build built business but buy by call called calls came can car care carry case cat cause certain
change changed child children city class clear close cold come comes coming common company considered
continued could country course created cut dark day days decided did died different do does dog doing done
door down draw during each early earth eat end enough etc even ever every everyone everything expected eye
face fact fall family far fast father feel feels feet fell felt few field find fine fire first fish five
followed food foot for form found four friend friends from front full game gave get gets getting girl give
gives giving go goes going good got great green grew group grow had half hand happen happened happy hard has
have he head hear heard hears hello help her here hi high him his hold home hope horse hot hour house how
however i idea if important in included inside into is it its job just keep keeps kept killed kind king knew
know land large last late later learn learned leave leaves led left less let lets letter life light like line
list little live lived lives long look looked looking looks lost lot love loved low made make makes making man
many may maybe me mean men met might mind minute miss money more morning most mother move moved moves much
must my name near need never new next nice night no nobody not nothing now number of off offered often oh ok
okay old on once one only open opened or order other our out over own page paid paper parents part pass passed
people per perhaps person picture place plan play played plays please pm point possible power problem public
pull pulled put puts question quick quite rain raised ran reached read ready real really red remained remember
remembered reported required rest right river road room round run runs said same sat saw say saying says
school sea second see seem seemed seems seen sell send sent sentence served set several shall she ship short
should show showed shows side simple since sing sit six size sleep slow small so sold some somebody someone
something sometimes song soon sorry sound speak spent spoke stand start state stay stayed still stood stop
stopped story street strong students study such suggested sun sure table take takes taking talk tell tells ten
than thank thanks that the their them then there these they thing things think thinking this those though
thought three through time times to today together told too took top toward town tree tried tries true try
turn two under understand understood until up upon us use used uses using very via voice wait waited walk
walked want wanted wants war warm was watch watched water way ways we week well went were what when where
which while white who whole why will wind with without woman women won word words work worked works world
would write writes wrote yeah year years yes yet you young your yours
""".split())


def _bases(w: str):
    l = re.sub(r"[’']s$", "", w.lower())
    return [l, re.sub(r"s$", "", l), re.sub(r"es$", "", l), re.sub(r"ed$", "", l), re.sub(r"d$", "", l),
            re.sub(r"ing$", "", l), re.sub(r"ing$", "e", l), re.sub(r"ly$", "", l), re.sub(r"ies$", "y", l),
            re.sub(r"ied$", "y", l)]


def is_interesting(w: str) -> bool:
    """Worth explaining? (not an everyday word, not an acronym)"""
    if not w or len(w) < 3 or len(w) > 30 or re.fullmatch(r"[A-Z]{2,}", w):
        return False
    return not any(b in COMMON for b in _bases(w))
