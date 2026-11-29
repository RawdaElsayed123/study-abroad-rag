from src.text_cleaner import clean_text


def test_clean_text_removes_extra_spaces():
    text = "Hello     World"
    result = clean_text(text)

    assert result == "Hello World"


def test_clean_text_removes_extra_newlines():
    text = "Hello\n\n\n\nWorld"
    result = clean_text(text)

    assert result == "Hello\n\nWorld"


def test_clean_text_removes_invisible_characters():
    text = "Hello\u200b World\ufeff"
    result = clean_text(text)

    assert result == "Hello World"


def test_clean_text_removes_spaces_before_punctuation():
    text = "Hello , World !"
    result = clean_text(text)

    assert result == "Hello, World!"


def test_clean_text_strips_whitespace():
    text = "   Hello World   "
    result = clean_text(text)

    assert result == "Hello World"


def test_clean_text_preserves_email_and_domain_urls():
    assert clean_text("info@studyabroad.com.co") == "info@studyabroad.com.co"
    assert clean_text("www.studyabroad.com.co") == "www.studyabroad.com.co"


def test_clean_text_preserves_url_path():
    url = "https://www.studyabroad.com.co/contact/admissions.html"

    assert clean_text(url) == url


def test_clean_text_still_spaces_sentence_punctuation_in_both_languages():
    text = "Hello.World مرحبا.كيف حالك؟"

    assert clean_text(text) == "Hello. World مرحبا. كيف حالك؟"


def test_clean_text_preserves_addresses_and_cleans_surrounding_sentences():
    text = (
        "Contact info@studyabroad.com.co and visit "
        "www.studyabroad.com.co/contact. Thanks.Next مرحبا.كيف الحال؟"
    )

    assert clean_text(text) == (
        "Contact info@studyabroad.com.co and visit "
        "www.studyabroad.com.co/contact. Thanks. Next مرحبا. كيف الحال؟"
    )
