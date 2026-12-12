from opspilot.integrations import knowledge


def test_damage_question_finds_damage_policy():
    assert knowledge.search("my plates arrived broken and damaged")[0]["id"] == "KB-02"


def test_wholesale_question_finds_trade_program():
    assert knowledge.search("bulk wholesale pricing for our hotel")[0]["id"] == "KB-06"


def test_unrelated_query_returns_nothing():
    assert knowledge.search("quantum chromodynamics") == []


def test_tokenize_stems_plurals_and_drops_stopwords():
    assert knowledge.tokenize("The refunds for my orders") == ["refund", "order"]
