"""Precision-aware historical dates; no implicit calendar or invented midpoint."""
from __future__ import annotations

from typing import Literal
from pydantic import Field, model_validator
from .project import StrictModel, fail

Calendar = Literal["unspecified","gregorian","julian"]
Match = Literal["definite","possible","unknown","disjoint"]
YEAR_MIN=-100000
YEAR_MAX=100000

def leap(year,calendar):
    if calendar=="julian":
        return year%4==0
    if calendar=="gregorian":
        return year%4==0 and (year%100!=0 or year%400==0)
    fail("leap year requires explicit calendar")

def days_in_month(year,month,calendar):
    if not 1<=month<=12:
        fail("month outside 1–12")
    return (31,29 if leap(year,calendar) else 28,31,30,31,30,31,31,30,31,30,31)[month-1]

def day_number(year,month,day,calendar):
    """Integer Julian day number for the civil date (astronomical year 0 = 1 BCE)."""
    if calendar not in ("gregorian","julian"):
        fail("day number requires an explicit calendar")
    if type(year) is not int or type(month) is not int or type(day) is not int or not YEAR_MIN<=year<=YEAR_MAX+1 or not 1<=month<=12 or not 1<=day<=days_in_month(year,month,calendar):
        fail("invalid civil date")
    a=(14-month)//12
    y=year+4800-a
    m=month+12*a-3
    common=day+(153*m+2)//5+365*y+y//4
    return common-y//100+y//400-32045 if calendar=="gregorian" else common-32083

class HistoricalDate(StrictModel):
    year:int=Field(ge=YEAR_MIN,le=YEAR_MAX)
    month:int|None=Field(default=None,ge=1,le=12)
    day:int|None=Field(default=None,ge=1,le=31)
    calendar:Calendar="unspecified"
    original:str=Field(min_length=1,max_length=500)

    @model_validator(mode="after")
    def valid(self):
        if self.calendar=="unspecified" and (self.month is not None or self.day is not None):
            fail("month/day precision requires an explicit calendar; retain unknown date in original text")
        if self.day is not None and (self.month is None or self.day>days_in_month(self.year,self.month,self.calendar)):
            fail("invalid day for the declared month/calendar")
        return self

    def bounds(self):
        """Axis and closed integer bounds for the stated precision."""
        y,m,d=self.year,self.month,self.day
        if self.calendar=="unspecified":
            return "year",y,y
        c=self.calendar
        if d is not None:
            v=day_number(y,m,d,c)
            return "day",v,v
        if m is not None:
            return "day",day_number(y,m,1,c),day_number(y,m,days_in_month(y,m,c),c)
        return "day",day_number(y,1,1,c),day_number(y,12,31,c)

class DateRange(StrictModel):
    earliest:HistoricalDate
    latest:HistoricalDate|None=None

    @model_validator(mode="after")
    def ordered(self):
        self.bounds()
        return self

    def bounds(self):
        axis,lo,hi=self.earliest.bounds()
        if self.latest is not None:
            ax,latest_lo,latest_hi=self.latest.bounds()
            if axis!=ax or lo>latest_hi:
                fail("date range endpoints must be comparable and ordered")
            hi=latest_hi
        return axis,lo,hi

class Temporal(StrictModel):
    kind:Literal["occurrence","span","unknown"]="unknown"
    start:DateRange|None=None
    end:DateRange|None=None
    open_end:bool=False
    original:str=Field(default="",max_length=1000)

    @model_validator(mode="after")
    def valid(self):
        if self.kind=="unknown":
            if self.start is not None or self.end is not None or self.open_end:
                fail("unknown temporal record cannot assert endpoints")
            return self
        if self.start is None:
            fail("dated temporal record requires a start")
        axis,lo,_=self.start.bounds()
        if self.kind=="occurrence":
            if self.end is not None or self.open_end:
                fail("occurrence has one uncertain date range, not a duration")
        elif self.open_end:
            if self.end is not None:
                fail("explicitly open end cannot also have an end date")
        elif self.end is None:
            fail("span requires an exclusive end or explicitly open end")
        else:
            ax,_,hi=self.end.bounds()
            if ax!=axis or lo>=hi:
                fail("no nonempty interval exists for these endpoint bounds")
        return self

    def match(self,query:DateRange)->Match:
        """Quantify intersection over every admissible nonempty interval.

        Occurrences are one unknown member of their inclusive date range.
        Span endpoints vary independently subject to start < exclusive end.
        DateRange queries are inclusive of both precision envelopes.
        """
        if self.kind=="unknown":
            return "unknown"
        axis,s0,s1=self.start.bounds()
        qa,q0,q1=query.bounds()
        if qa!=axis:
            return "unknown"
        q1+=1
        if self.kind=="occurrence":
            if s1<q0 or s0>=q1:
                return "disjoint"
            return "definite" if q0<=s0 and s1<q1 else "possible"
        if self.open_end:
            return "definite" if s1<q1 else "possible" if s0<q1 else "disjoint"
        _,e0,e1=self.end.bounds()
        if s0>=q1 or e1<=q0:
            return "disjoint"
        # Exclude impossible endpoint choices (empty or reversed intervals).
        latest_start=min(s1,e1-1)
        earliest_end=max(e0,s0+1)
        return "definite" if latest_start<q1 and earliest_end>q0 else "possible"

def nominal_date(year):
    from .history import year_text
    return HistoricalDate(year=year,original=year_text(year))

def legacy_interval(start,end):
    return Temporal(kind="span",start=DateRange(earliest=nominal_date(start)),
                    end=DateRange(earliest=nominal_date(end)) if end is not None else None,
                    open_end=end is None,original="Migrated v1 half-open astronomical-year interval")

def legacy_occurrence(year):
    return Temporal(kind="occurrence",start=DateRange(earliest=nominal_date(year)),
                    original="Migrated v1 year-only event")

def describe(query):
    axis,lo,hi=query.bounds()
    return {"axis":axis,"inclusive_bounds":[lo,hi],
            "original_start":query.earliest.original,
            "original_end":query.latest.original if query.latest else query.earliest.original}
