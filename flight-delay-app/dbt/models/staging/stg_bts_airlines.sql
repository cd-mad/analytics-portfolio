-- BTS airline codes with names, minus legal suffixes ("Southwest Airlines Co." -> "Southwest Airlines").
select
    trim(code)                                                      as airline
    , trim(description)                                             as airline_legal_name
    , trim(regexp_replace(
        trim(description)
        , r',?\s+(Inc\.?|Co\.?|Corp\.?|Corporation|LLC|Ltd\.?|d/b/a .*)$'
        , ''
    ))                                                              as airline_name
from {{ source('raw', 'bts_airlines') }}
