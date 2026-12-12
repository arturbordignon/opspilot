from opspilot import kb


def test_damage_question_finds_damage_policy():
    assert kb.search("my plates arrived broken and damaged")[0]["id"] == "KB-02"


def test_wholesale_question_finds_trade_program():
    assert kb.search("bulk wholesale pricing for our hotel")[0]["id"] == "KB-06"


def test_unrelated_query_returns_nothing():
    assert kb.search("quantum chromodynamics") == []


def test_tokenize_stems_plurals_and_drops_stopwords():
    assert kb.tokenize("The refunds for my orders") == ["refund", "order"]
