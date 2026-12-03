from fractions import Fraction
import pytest
from aetheratlas.segment import Rational,Segment
from aetheratlas.project import AtlasError

def test_segment_rational():
    r=Rational(numerator=480,denominator=24)
    assert Fraction(r.numerator,r.denominator)==20
    with pytest.raises(ValueError):
        Rational(numerator=0,denominator=24)
