from collections import Counter
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parent / 'Validation Falses'
ROWS = [row for file in sorted((ROOT/'FN').glob('*/*.json')) for row in json.loads(file.read_text())]

RULES = [
 ('build-specialization', r"process\.env\.|node_env|\b__(?:vue_prod_devtools|intlify_prod_devtools|dev)__\b|shoulddoubleinvokeuserfnsinhooksdev|(?:omits?|remov\w*|stripp\w*|missing|guard\w*)[^.]{0,75}(?:development.only|production.only|devtools|(?:build.time|feature|environment) flag)|(?:development.only|production.only|devtools)[^.]{0,75}(?:omitt\w*|remov\w*|stripp\w*|missing|absent)"),
 ('inlining', r'\binlin(?:ed|ing|es|e)\b|\biife\b|immediately.invoked|\bconstant.fold|\b(?:specializ\w*|hardcod\w*)\b.{0,70}\b(?:helper|external|constant)\b|\b(?:helper|external)\b.{0,65}\b(?:hardcod\w*|constant.fold\w*)\b'),
 ('scope-and-arguments', r'\bshadow(?:ing|s|ed)\b|naming collision|name collision|scope (?:error|resolution|chain)|(?:incorrect|wrong|different|missing|changed|swapped) (?:parameter|argument)|(?:parameter|argument) (?:order|position|count|mismatch|mapping (?:mismatch|error)|usage)|rest parameter|\bthis.binding\b'),
 ('bindings-and-context', r'(?:missing|unknown|unverif\w*|unmapped|incorrect|different|mismatch\w*)\b.{0,55}\bexternal (?:binding|variable|dependenc|reference|function)|external (?:binding|variable|dependenc|reference)\w* (?:mismatch|uncertainty|error)|(?:without|lack of|no) (?:explicit )?(?:evidence|context|confirmation|guarantee|information|proof)|(?:cannot|can.t|could not) (?:be )?(?:verify|assume|confirm|establish|determined)|(?:undefined|undeclared|unresolved) (?:binding|variable|identifier|reference)|(?:not defined|not declared) (?:within|in|locally)|(?:surrounding|enclosing) scope|cannot be inferred|different private field'),
]
BEHAVIOR = r'property|field|reference|condition|logic|return|assign|exception|\bthrow|side.effect|evaluat|invok|\bcall|\bvalue|coerc|precedence|\bbranch|operator|\bloop|\btype|comparison|interpol|behavior|equival'
def classify(s):
    clean=' '.join(s.lower().replace('**','').split())
    hit=[(label,m.group(),m.start()) for label, expr in RULES if (m:=re.search(expr,clean))]
    if hit:
        # Build guards and inlining are concrete mechanisms that may be
        # described after an initial generic claim about changed behavior.
        return hit[0][0], hit[0][1], [v[0] for v in hit]
    reason = re.sub(r'^the bundled function is (?:not semantically equivalent|not equivalent) to the source function[.!]?\s*', '', clean)
    if re.search(BEHAVIOR, reason) and len(reason) > 35:
        return 'behavior-difference', reason[:350], []
    return 'unclear', clean[:200], []

LABELS = {
    'behavior-difference': 'Claimed change in behavior',
    'bindings-and-context': 'External bindings or missing context',
    'inlining': 'Helper inlining or constant substitution',
    'build-specialization': 'Build or runtime specialization',
    'scope-and-arguments': 'Scope or argument correspondence',
    'unclear': 'Unclear reason',
    'flipped-to-T': 'Changed to T on replay',
}

if __name__ == '__main__':
    counts, length_stops = Counter(), Counter()
    cases = []
    for row in ROWS:
        replay = row['explanationReplay']
        verdict = replay['verdict']
        raw_verdict, _, explanation = replay['output']['message']['content'].strip().partition('\n')
        assert raw_verdict == verdict and verdict in ('T', 'F')
        label, evidence, cues = classify(explanation) if verdict == 'F' else ('flipped-to-T', '', [])
        limited = replay['output'].get('done_reason') == 'length'
        counts[label] += 1
        length_stops[label] += limited
        cases.append({'id': row['id'], 'subject': row['subject'], 'replayVerdict': verdict,
                      'category': label, 'textEvidence': evidence, 'categoriesWithMatchingCues': cues,
                      'reachedTokenLimit': limited})
    assert len({case['id'] for case in cases}) == len(cases) == 1422
    assert counts['flipped-to-T'] == 403
    out = ROOT / 'FN-CLASSIFICATION.json'
    out.write_text(json.dumps({'counts': dict(counts), 'tokenLimitCounts': dict(length_stops),
                               'cases': cases}, ensure_ascii=False, indent=2) + '\n')
    print(counts)
    print(length_stops)
