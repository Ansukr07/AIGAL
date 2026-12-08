from types import SimpleNamespace

from legal_ai_agents.user_side import (LawyerProfile, clarify, guide, handle_message, match, route,
                                       suggest_topic)


def test_topic_and_intents():
    assert suggest_topic("My landlord kept my deposit") == "property"
    assert suggest_topic("hello there friend") == "other"
    assert route("My phone seller refused a refund").intent == "guidance"
    assert route("Please summarize this notice document").intent == "document"
    assert route("do i need a lawyer for this refund?").intent == "triage"
    assert route("find me a lawyer for a refund case").intent == "find_lawyer"
    assert route("hi").intent == "clarify"
    assert route("something happened to me yesterday").intent == "clarify"


def test_clarify_asks_for_missing_facts():
    c = clarify("The seller sent a defective phone and refuses to refund", "consumer")
    assert c.needs_clarification and 1 <= len(c.questions) <= 3
    assert "when" in c.missing


def test_clarify_empty():
    assert clarify("", "other").needs_clarification


def test_clarify_not_needed_when_detailed():
    text = ("On 12/10/2026 I bought a phone in Bengaluru for Rs 20000 from a seller, order id 123, bill and "
            "screenshots attached. It was defective, I emailed customer care twice and they refused a refund "
            "so I want to know what options I have next.")
    assert not clarify(text, "consumer").needs_clarification


class FakeProvider:
    def __init__(self, chunks):
        self.chunks = chunks

    def hybrid_search(self, query, top_k=4):
        return self.chunks[:top_k]


def test_guide_without_sources_is_honest():
    g = guide("phone refund refused", "consumer")
    assert g.sources == [] and "cannot yet" in g.summary
    assert len(g.steps) == 5 and g.disclaimer


def test_guide_with_sources_marks_unchecked():
    chunk = SimpleNamespace(source_id="s1", citation="Act 35 of 2019", text="x" * 1000)
    g = guide("phone refund refused", "consumer", FakeProvider([chunk]))
    assert g.status == "Primary-source excerpts need review"
    assert g.sources[0]["status"] == "unchecked" and len(g.sources[0]["excerpt"]) == 600


PROFILES = [
    LawyerProfile("A", ["consumer"], "Bengaluru", ["kannada"], 10, True),
    LawyerProfile("B", ["consumer"], "Delhi", ["hindi"], 3, False),
    LawyerProfile("C", ["criminal"], "Bengaluru", [], 30, True),
]


def test_match_ranks_and_excludes_topic_mismatch():
    result = match("consumer", PROFILES, city="Bengaluru")
    assert [m.profile.name for m in result] == ["A", "B"]
    assert any("not verified" in r for r in result[1].reasons)


def test_match_empty():
    assert match("family", PROFILES) == []


def test_handle_message_paths():
    assert "questions" in handle_message("hi")
    out = handle_message("My phone seller refused a refund", FakeProvider([]))
    assert out["intent"] == "guidance" and out["guidance"].steps
    out = handle_message("find me a lawyer for a refund case", profiles=PROFILES, city="Bengaluru")
    assert out["matches"][0].profile.name == "A"


def test_hindi_and_kannada_routing():
    assert suggest_topic("मेरे मकान मालिक ने किराया नहीं लौटाया") == "property"
    assert suggest_topic("ನನ್ನ ಸಂಬಳ ಕೊಟ್ಟಿಲ್ಲ") == "employment"
    assert suggest_topic("दुकानदार ने रिफंड नहीं दिया") == "consumer"
    assert route("मुझे रिफंड चाहिए").intent == "guidance"


def test_guide_says_english_only_for_hindi_and_kannada():
    for text in ("रिफंड नहीं मिला", "ಮರುಪಾವತಿ ಸಿಗಲಿಲ್ಲ"):
        g = guide(text, "consumer")
        assert g.summary.startswith("Legal sources are searchable in English only for now.")
    assert "English only" not in guide("phone refund refused", "consumer").summary
