"""Presidio base configuration for Chinese member data: known names and number patterns, no word boundaries.

Two traps found in the W06 POC (2026-10-15) and kept out of student time:
- Presidio's own deny_list wraps each term in word boundaries. Chinese sentences have no spaces, so a member's
  name inside a note ("王志强说配送要提前约") is not matched. known_name_recognizer builds a plain alternation.
- The built-in encrypt operator uses a random IV and hash adds a random salt (since 2.2.361): the same name gives a
  different value every time, so neither can serve as a stable pseudonym. Stable codes are the customer's choice
  (keyed HMAC or a local mapping table) and plug in as a custom operator.
spaCy zh_core_web_sm is the NLP engine (tokens only). Its PERSON entities are optional (use_ner=True): in the POC
they found 59 of 83 names in notes and tagged store names such as 王府井 as persons.
"""
import re
from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerRegistry
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig

LANGUAGE = 'zh'
PATTERNS = {
    # Not inside hex ids (evidence_id, member_id): 2026-11-06 an evidence_id holding 16126445694 was masked on the way to
    # the model, which then cited the broken id (UNKNOWN_EVIDENCE). Same boundary as scan.py, both letter cases.
    'CN_MOBILE': r'(?<![0-9a-fA-F])1[3-9]\d{9}(?![0-9a-fA-F])',
    'CN_MOBILE_MASKED': r'(?<!\d)1[3-9]\d\*{4}\d{4}(?!\d)',
    'CN_ID_CARD': r'(?<![0-9A-Za-z])\d{17}[\dXx](?![0-9A-Za-z])',
    'QH_MEMBER_NO': r'(?<![0-9A-Za-z])QH\d{8}(?!\d)',
    'POS_MEMBER_NO': r'(?<![0-9A-Za-z])POS\d{3,}(?!\d)',
}

def pattern_recognizers(entities=None):
    return [PatternRecognizer(supported_entity=e, supported_language=LANGUAGE, patterns=[Pattern(e.lower(), rx, 1.0)])
            for e, rx in PATTERNS.items() if entities is None or e in entities]

def known_name_recognizer(names, entity='KNOWN_MEMBER'):
    """Exact names known for the members in this result. Longest first, so 王志强 wins over 王志."""
    names = sorted({n for n in names if isinstance(n, str) and len(n.strip()) >= 2}, key=len, reverse=True)
    if not names: return None
    return PatternRecognizer(supported_entity=entity, supported_language=LANGUAGE,
                             patterns=[Pattern('known_name', '|'.join(re.escape(n) for n in names), 1.0)])

_ENGINES = {}

def build_analyzer(use_ner=False, model='zh_core_web_sm'):
    key = (use_ner, model)
    if key not in _ENGINES:
        nlp = NlpEngineProvider(nlp_configuration={'nlp_engine_name': 'spacy', 'models': [{'lang_code': LANGUAGE, 'model_name': model}]}).create_engine()
        registry = RecognizerRegistry(supported_languages=[LANGUAGE])
        for r in pattern_recognizers(): registry.add_recognizer(r)
        if use_ner:
            from presidio_analyzer.predefined_recognizers import SpacyRecognizer
            registry.add_recognizer(SpacyRecognizer(supported_language=LANGUAGE, supported_entities=['PERSON']))
        _ENGINES[key] = AnalyzerEngine(nlp_engine=nlp, registry=registry, supported_languages=[LANGUAGE])
    return _ENGINES[key]

def analyze(text, names=(), use_ner=False, entities=None):
    """Findings in one text: the registered patterns plus this call's known names."""
    extra = [r for r in [known_name_recognizer(names)] if r]
    return build_analyzer(use_ner).analyze(text, language=LANGUAGE, ad_hoc_recognizers=extra, entities=entities)

def anonymize(text, findings, operators):
    """operators: {entity: OperatorConfig}; use OperatorConfig('custom', {'lambda': fn}) for a stable code."""
    return AnonymizerEngine().anonymize(text, findings, operators).text

def replace_with(fn):
    """Custom operator from a function original_text -> replacement (for example a keyed HMAC code)."""
    return OperatorConfig('custom', {'lambda': fn})
