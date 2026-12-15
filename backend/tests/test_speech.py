from app.speech import prepare


def test_it_is_read_the_english_way_in_hungarian_text():
    assert "ájtí" in prepare("Az IT területen dolgozom.", "hu")
    assert "íté" not in prepare("Az IT területen dolgozom.", "hu")


def test_hungarian_suffix_after_a_term_is_kept():
    assert prepare("Az IT-ben és az API-k között.", "hu").startswith("Az ájtí-ben és az éj pí áj-k")


def test_terms_are_not_replaced_inside_words():
    assert prepare("A digital ITALIA nem változik.", "hu") == "A digital ITALIA nem változik."


def test_english_documents_keep_the_original_text():
    assert prepare("The IT team.", "en") == "The IT team."


def test_hungarian_abbreviations_are_spoken_out():
    assert prepare("Sok dolog, pl. ez, kb. húsz darab.", "hu") == "Sok dolog, például ez, körülbelül húsz darab."


def test_a_final_abbreviation_keeps_its_sentence_end():
    out = prepare("Almák, körték stb. Aztán jön más.", "hu")
    assert "és a többi. Aztán" in out


def test_paragraphs_and_headings_end_with_punctuation():
    out = prepare("Bevezetés\n\nEz egy mondat", "hu", kind="heading")
    assert out == "Bevezetés. Ez egy mondat."


def test_tenant_glossary_wins_over_the_built_in_lexicon():
    assert prepare("Az IT jó.", "hu", {"IT": "itt"}) == "Az itt jó."
    assert "Zsolti" in prepare("Szia Zs!", "hu", {"Zs": "Zsolti"})


def test_lowercase_glossary_keys_match_any_case():
    assert prepare("Cloud és CLOUD.", "hu") == "klaud és klaud."
