"""Invalidacija kesa lokacija (#24).

Redis kes popularnih lokacija i top autora pravi se u zadatku #24 (didi40904). Dok ga nema, ova funkcija ne radi nista,
ali je svaka izmena koja utice na njega vec zove, pa #24 samo popuni njeno telo i nista drugo ne dira.

Zove se posle commit-a kad se: doda, izmeni ili obrise lokacija (#19), promeni ili obrise ocena (#21) i
promeni broj omiljenih (#22).
"""


def invalidate_location_caches() -> None:
    """Brise kesirane liste koje zavise od lokacija, ocena i omiljenih. TODO(#24): obrisati kljuceve iz Redis-a."""
