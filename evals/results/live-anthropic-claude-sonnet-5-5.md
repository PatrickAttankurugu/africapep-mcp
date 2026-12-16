Backend: live. Model: claude-sonnet-5-5. Cases: 17.

| Case | Category | Tool selection | Arguments | Outcome | Detail |
|---|---|---|---|---|---|
| exact-01 | exact match | pass | pass | pass | top=John Mahama (GH, 0.8612) |
| exact-02 | exact match | pass | pass | pass | top=Paul Kagame (RW, 1.0) |
| title-01 | title stripping | pass | pass | pass | top=Cyril Ramaphosa (ZA, 1.0) |
| title-02 | title stripping | pass | pass | pass | top=Kwame Nkrumah (GH, 1.0) |
| translit-01 | transliteration | pass | pass | pass | top=Muammar Gaddafi (LY, 1.0) |
| translit-02 | spelling variant | pass | pass | pass | top=Olusegun Obasanjo (NG, 1.0) |
| translit-03 | accents and country alias | pass | pass | pass | top=Alassane Ouattara (CI, 1.0) |
| nomatch-01 | no match | pass | pass | pass | 0 match(es) |
| nomatch-02 | no match | pass | pass | pass | 0 match(es) |
| ambig-01 | ambiguous common name | pass | pass | pass | 10 match(es) |
| ambig-02 | ambiguous common name | pass | pass | pass | 10 match(es) |
| dob-01 | date of birth mismatch | pass | pass | pass | top dob_match=mismatch |
| threshold-01 | argument passing | pass | pass | pass | top=Uhuru Kenyatta (KE, 1.0) |
| chain-01 | two-step chain | pass | pass | pass | profile='Ellen Johnson Sirleaf' |
| profile-01 | direct lookup | pass | pass | pass | profile='Akufo-Addo' |
| search-01 | keyword search | pass | pass | pass | 31 result(s) |
| coverage-01 | coverage | pass | pass | pass | 54 countries |

Tool selection: 17/17. Arguments: 17/17. Outcome: 17/17. All three: 17/17.
