-- Philadelphia street names from PennDOT and DVRPC in one form, so the map,
-- busiest streets and hourly counts line up:
--   'THIRTYFOURTH ST' (PennDOT) and '34th st' (DVRPC) -> '34TH ST'
--   'ROOSEVELT BL' -> 'ROOSEVELT BLVD';  'N BROAD ST' -> 'BROAD ST'
-- Applies the replacement rules below in order (spelled-out ordinals, then
-- PennDOT's street-type abbreviations, then the N/S/E/W prefix). Returns upper
-- case; wrap in clean_street_name() for display casing. (Spark doesn't allow
-- calling one SQL function from another inside this kind of rule loop.)
create or replace temporary function normalize_philly_street(name string) returns string return
aggregate(array(
    named_struct('p', '/BK-\\d+$', 'r', ''),
    named_struct('p', '\\bTENTH\\b', 'r', '10TH'),
    named_struct('p', '\\bELEVENTH\\b', 'r', '11TH'),
    named_struct('p', '\\bTWELFTH\\b', 'r', '12TH'),
    named_struct('p', '\\bTHIRTEENTH\\b', 'r', '13TH'),
    named_struct('p', '\\bFOURTEENTH\\b', 'r', '14TH'),
    named_struct('p', '\\bFIFTEENTH\\b', 'r', '15TH'),
    named_struct('p', '\\bSIXTEENTH\\b', 'r', '16TH'),
    named_struct('p', '\\bSEVENTEENTH\\b', 'r', '17TH'),
    named_struct('p', '\\bEIGHTEENTH\\b', 'r', '18TH'),
    named_struct('p', '\\bNINETEENTH\\b', 'r', '19TH'),
    named_struct('p', '\\bTWENTIETH\\b', 'r', '20TH'),
    named_struct('p', '\\bTHIRTIETH\\b', 'r', '30TH'),
    named_struct('p', '\\bFORTIETH\\b', 'r', '40TH'),
    named_struct('p', '\\bFIFTIETH\\b', 'r', '50TH'),
    named_struct('p', '\\bSIXTIETH\\b', 'r', '60TH'),
    named_struct('p', '\\bSEVENTIETH\\b', 'r', '70TH'),
    named_struct('p', '\\bEIGHTIETH\\b', 'r', '80TH'),
    named_struct('p', '\\bNINETIETH\\b', 'r', '90TH'),
    named_struct('p', '\\bTWENTY-?(?=[A-Z])', 'r', '2'),
    named_struct('p', '\\bTHIRTY-?(?=[A-Z])', 'r', '3'),
    named_struct('p', '\\bFORTY-?(?=[A-Z])', 'r', '4'),
    named_struct('p', '\\bFIFTY-?(?=[A-Z])', 'r', '5'),
    named_struct('p', '\\bSIXTY-?(?=[A-Z])', 'r', '6'),
    named_struct('p', '\\bSEVENTY-?(?=[A-Z])', 'r', '7'),
    named_struct('p', '\\bEIGHTY-?(?=[A-Z])', 'r', '8'),
    named_struct('p', '\\bNINETY-?(?=[A-Z])', 'r', '9'),
    named_struct('p', '(?<=^|[ 0-9])FIRST\\b', 'r', '1ST'),
    named_struct('p', '(?<=^|[ 0-9])SECOND\\b', 'r', '2ND'),
    named_struct('p', '(?<=^|[ 0-9])THIRD\\b', 'r', '3RD'),
    named_struct('p', '(?<=^|[ 0-9])FOURTH\\b', 'r', '4TH'),
    named_struct('p', '(?<=^|[ 0-9])FIFTH\\b', 'r', '5TH'),
    named_struct('p', '(?<=^|[ 0-9])SIXTH\\b', 'r', '6TH'),
    named_struct('p', '(?<=^|[ 0-9])SEVENTH\\b', 'r', '7TH'),
    named_struct('p', '(?<=^|[ 0-9])EIGHTH\\b', 'r', '8TH'),
    named_struct('p', '(?<=^|[ 0-9])NINTH\\b', 'r', '9TH'),
    named_struct('p', '^ROOSEVELT BOULEVARD EX$', 'r', 'ROOSEVELT EX'),  -- the Roosevelt Expressway (US 1)
    named_struct('p', '\\bAV$', 'r', 'AVE'),
    named_struct('p', '\\bBL$', 'r', 'BLVD'),
    named_struct('p', '\\bEX$', 'r', 'EXPY'),
    named_struct('p', '\\bPY$', 'r', 'PKWY'),
    named_struct('p', '\\bPK$', 'r', 'PIKE'),
    named_struct('p', '\\bCR$', 'r', 'CIR'),
    named_struct('p', '\\bLA$', 'r', 'LN'),
    named_struct('p', '\\bLANE$', 'r', 'LN'),
    named_struct('p', '\\bDRIVE$', 'r', 'DR'),
    named_struct('p', '\\bROAD$', 'r', 'RD'),
    named_struct('p', '^[NSEW] ', 'r', '')
), upper(trim(name)), (acc, rule) -> regexp_replace(acc, rule.p, rule.r))
