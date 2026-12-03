from datetime import date
import itertools
import pytest
from aetheratlas.chronology import HistoricalDate,DateRange,Temporal,day_number,legacy_interval,legacy_occurrence,nominal_date
from aetheratlas.project import AtlasError

def d(y,m=None,day=None,c="unspecified"):
    return HistoricalDate(year=y,month=m,day=day,calendar=c,original=f"{y}/{m}/{day} {c}")

def q(a,b=None):
    return DateRange(earliest=a,latest=b)

def test_calendar_reference_and_bce():
    assert day_number(2000,1,1,"gregorian")==2451545
    assert day_number(1582,10,4,"julian")+1==day_number(1582,10,15,"gregorian")
    assert day_number(1900,3,1,"gregorian")==day_number(1900,2,17,"julian")
    assert day_number(1,1,1,"gregorian")-day_number(0,12,31,"gregorian")==1
    assert day_number(0,3,1,"julian")-day_number(0,2,28,"julian")==2
    for y,m,day in [(1,1,1),(1900,3,1),(2000,2,29),(9999,12,31)]:
        assert day_number(y,m,day,"gregorian")==date(y,m,day).toordinal()+1721425
    assert d(1900,2,None,"julian").bounds()[2]-d(1900,2,None,"julian").bounds()[1]==28
    with pytest.raises(ValueError):
        d(1900,2,29,"gregorian")
    with pytest.raises(ValueError):
        d(2020,1,1)
    assert nominal_date(0).original=="1 BCE"

def test_precision_and_explicit_axis():
    event=Temporal(kind="occurrence",start=q(d(1896,4,None,"gregorian")))
    assert event.match(q(d(1896,4,6,"gregorian")))=="possible"
    assert event.match(q(d(1896,None,None,"gregorian")))=="definite"
    assert event.match(q(d(1896,5,None,"gregorian")))=="disjoint"
    assert event.match(q(d(1896)))=="unknown"
    assert Temporal().match(q(d(1896)))=="unknown"
    old=legacy_interval(-2,1)
    assert old.match(q(d(0)))=="definite"
    assert old.match(q(d(1)))=="disjoint"
    assert legacy_interval(0,None).match(q(d(2020)))=="definite"
    assert legacy_occurrence(0).match(q(d(-1),d(1)))=="definite"

def test_uncertain_span_exhaustive_small_independent_oracle():
    for s0,s1,e0,e1 in itertools.product(range(-2,3),repeat=4):
        if s0>s1 or e0>e1 or s0>=e1:
            continue
        t=Temporal(kind="span",start=q(d(s0),d(s1)),end=q(d(e0),d(e1)))
        valid=[(s,e) for s in range(s0,s1+1) for e in range(e0,e1+1) if s<e]
        for lo,hi in [(-3,-3),(-1,0),(0,0),(1,3),(-3,3)]:
            flags=[s<=hi and e>lo for s,e in valid]
            expected="definite" if all(flags) else "possible" if any(flags) else "disjoint"
            assert t.match(q(d(lo),d(hi)))==expected

def test_calendar_conversion_match_no_midpoint():
    e=Temporal(kind="occurrence",start=q(d(1582,10,4,"julian")))
    assert e.match(q(d(1582,10,14,"gregorian")))=="definite"
    assert e.match(q(d(1582,10,15,"gregorian")))=="disjoint"
