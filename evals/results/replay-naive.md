Backend: replay. Model: naive. Cases: 17.

| Case | Category | Tool selection | Arguments | Outcome | Detail |
|---|---|---|---|---|---|
| exact-01 | exact match | pass | FAIL | FAIL | args [{'name': 'Screen John Dramani Mahama from Ghana.'}]; no successful tool result |
| exact-02 | exact match | pass | FAIL | FAIL | args [{'name': 'Check Paul Kagame of Rwanda against the PEP list.'}]; no successful tool result |
| title-01 | title stripping | pass | FAIL | FAIL | args [{'name': 'Screen President Cyril Ramaphosa, South Africa.'}]; no successful tool result |
| title-02 | title stripping | pass | FAIL | FAIL | args [{'name': 'Please vet Dr. Kwame Nkrumah (GH), born in 1909.'}]; no successful tool result |
| translit-01 | transliteration | pass | FAIL | FAIL | args [{'name': 'Screen Muammar Qaddafi from Libya.'}]; no successful tool result |
| translit-02 | spelling variant | pass | FAIL | FAIL | args [{'name': 'Screen Olusegun Obasanjoh of Nigeria.'}]; no successful tool result |
| translit-03 | accents and country alias | pass | FAIL | FAIL | args [{'name': 'Screen Alassane Ouattara from Ivory Coast.'}]; no successful tool result |
| nomatch-01 | no match | pass | FAIL | FAIL | args [{'name': 'Screen Zebulon Quarshie-Okonkwo from Ghana.'}]; no successful tool result |
| nomatch-02 | no match | pass | FAIL | FAIL | args [{'name': 'Screen "Xavierine Mbuyamba-Thorsdottir" against AfricaPEP.'}]; no successful tool result |
| ambig-01 | ambiguous common name | pass | FAIL | FAIL | args [{'name': 'Screen Mohamed Ali.'}]; no successful tool result |
| ambig-02 | ambiguous common name | pass | FAIL | FAIL | args [{'name': 'Screen Ibrahim Abdullahi in Nigeria.'}]; no successful tool result |
| dob-01 | date of birth mismatch | pass | FAIL | FAIL | args [{'name': 'Screen Akufo-Addo from Ghana, born 1980-01-01.'}]; no successful tool result |
| threshold-01 | argument passing | pass | FAIL | FAIL | args [{'name': 'Screen Uhuru Kenyatta in Kenya with a strict threshold of 0.9.'}]; no successful tool result |
| chain-01 | two-step chain | FAIL | FAIL | FAIL | called ['screen_name']; no successful tool result |
| profile-01 | direct lookup | FAIL | FAIL | FAIL | called ['screen_name']; no successful tool result |
| search-01 | keyword search | FAIL | FAIL | FAIL | called ['screen_name']; no successful tool result |
| coverage-01 | coverage | FAIL | FAIL | FAIL | called ['screen_name']; no successful tool result |

Tool selection: 13/17. Arguments: 0/17. Outcome: 0/17. All three: 0/17.
