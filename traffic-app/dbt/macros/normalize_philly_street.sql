{#
  Philadelphia street names from PennDOT and DVRPC in one form, so the map,
  busiest streets and hourly counts line up:
    'THIRTYFOURTH ST' (PennDOT) and '34th st' (DVRPC) -> '34TH ST'
    'ROOSEVELT BL' -> 'ROOSEVELT BLVD';  'N BROAD ST' -> 'BROAD ST'
  Applies the replacements below in order (spelled-out ordinals, then PennDOT's
  street-type abbreviations, then the N/S/E/W prefix), as nested regexp_replace
  calls. Returns upper case; wrap in clean_street_name() for display casing.
  'ROOSEVELT BOULEVARD EX' is the Roosevelt Expressway (US 1), not the Boulevard.
  Patterns are Java regexes, emitted as Spark raw strings (r'...').
#}
{% macro normalize_philly_street(name) %}
  {%- set rules = [
    ('/BK-\\d+$', ''),
    ('\\bTENTH\\b', '10TH'),
    ('\\bELEVENTH\\b', '11TH'),
    ('\\bTWELFTH\\b', '12TH'),
    ('\\bTHIRTEENTH\\b', '13TH'),
    ('\\bFOURTEENTH\\b', '14TH'),
    ('\\bFIFTEENTH\\b', '15TH'),
    ('\\bSIXTEENTH\\b', '16TH'),
    ('\\bSEVENTEENTH\\b', '17TH'),
    ('\\bEIGHTEENTH\\b', '18TH'),
    ('\\bNINETEENTH\\b', '19TH'),
    ('\\bTWENTIETH\\b', '20TH'),
    ('\\bTHIRTIETH\\b', '30TH'),
    ('\\bFORTIETH\\b', '40TH'),
    ('\\bFIFTIETH\\b', '50TH'),
    ('\\bSIXTIETH\\b', '60TH'),
    ('\\bSEVENTIETH\\b', '70TH'),
    ('\\bEIGHTIETH\\b', '80TH'),
    ('\\bNINETIETH\\b', '90TH'),
    ('\\bTWENTY-?(?=[A-Z])', '2'),
    ('\\bTHIRTY-?(?=[A-Z])', '3'),
    ('\\bFORTY-?(?=[A-Z])', '4'),
    ('\\bFIFTY-?(?=[A-Z])', '5'),
    ('\\bSIXTY-?(?=[A-Z])', '6'),
    ('\\bSEVENTY-?(?=[A-Z])', '7'),
    ('\\bEIGHTY-?(?=[A-Z])', '8'),
    ('\\bNINETY-?(?=[A-Z])', '9'),
    ('(?<=^|[ 0-9])FIRST\\b', '1ST'),
    ('(?<=^|[ 0-9])SECOND\\b', '2ND'),
    ('(?<=^|[ 0-9])THIRD\\b', '3RD'),
    ('(?<=^|[ 0-9])FOURTH\\b', '4TH'),
    ('(?<=^|[ 0-9])FIFTH\\b', '5TH'),
    ('(?<=^|[ 0-9])SIXTH\\b', '6TH'),
    ('(?<=^|[ 0-9])SEVENTH\\b', '7TH'),
    ('(?<=^|[ 0-9])EIGHTH\\b', '8TH'),
    ('(?<=^|[ 0-9])NINTH\\b', '9TH'),
    ('^ROOSEVELT BOULEVARD EX$', 'ROOSEVELT EX'),
    ('\\bAV$', 'AVE'),
    ('\\bBL$', 'BLVD'),
    ('\\bEX$', 'EXPY'),
    ('\\bPY$', 'PKWY'),
    ('\\bPK$', 'PIKE'),
    ('\\bCR$', 'CIR'),
    ('\\bLA$', 'LN'),
    ('\\bLANE$', 'LN'),
    ('\\bDRIVE$', 'DR'),
    ('\\bROAD$', 'RD'),
    ('^[NSEW] ', ''),
  ] -%}
  {%- set ns = namespace(expr='upper(trim(' ~ name ~ '))') -%}
  {%- for pattern, replacement in rules -%}
    {%- set ns.expr = "regexp_replace(" ~ ns.expr ~ ", r'" ~ pattern ~ "', '" ~ replacement ~ "')" -%}
  {%- endfor -%}
  {{ ns.expr }}
{%- endmacro %}
