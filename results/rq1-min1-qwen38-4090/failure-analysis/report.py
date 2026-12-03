"""Verify pair coverage and build two human-readable explanation reports."""
from collections import Counter
from pathlib import Path
from hashlib import sha256
import gzip
import json
import re
import sys

ROOT=Path(__file__).resolve().parent
def block(text, language=''):
    runs=re.findall(r'`+',text)
    fence='`'*max([3]+[len(run)+1 for run in runs])
    return fence+language+'\n'+text+'\n'+fence
def main():
    with gzip.open(ROOT/'false-pairs.jsonl.gz','rt') as f:
        rows={r['pair_id']:r for r in map(json.loads,f)}
    replay=[json.loads(s) for s in (ROOT/'explanations.jsonl').read_text().splitlines()]
    assert len(rows)==len(replay)==len({r['pair_id'] for r in replay})==532
    assert {r['pair_id'] for r in replay}==set(rows)
    prompt=(ROOT/'explanation-prompt.txt').read_bytes()
    protocol=json.loads((ROOT/'protocol.json').read_text())
    assert sha256(prompt).hexdigest()==protocol['explanation_prompt_sha256']
    long_path=ROOT/'supplemental.jsonl'
    longer={r['pair_id']:r for r in map(json.loads,long_path.read_text().splitlines())} if long_path.exists() else {}
    expected_long={r['pair_id'] for r in replay if r['raw_response']['choices'][0]['finish_reason']=='length' or not r['explanation'] or r['replay_verdict']=='invalid'}
    if '--final' in sys.argv:assert set(longer)==expected_long
    summary={}
    for kind,old,expected in [('FP','T',436),('FN','F',96)]:
        items=sorted((r for r in replay if r['error_type']==kind),key=lambda r:(r['subject'],r['pair_id']))
        assert len(items)==expected
        counts=Counter()
        sections=[]
        for r in items:
            base=rows[r['pair_id']]
            original='T' if base['rq1_verdict']=='accept' else 'F'
            truth='T' if base['match'] else 'F'
            assert r['subject']==base['subject'] and r['match']==base['match'] and old==original and old!=truth
            answer=r['raw_response']['choices'][0]
            content=answer['message']['content']
            v=r['replay_verdict']
            counts['same' if v==old else ('changed' if v==truth else 'invalid_first_line')]+=1
            counts['nonempty_response']+=bool(content.strip())
            counts['explanation_after_first_line']+=bool(r['explanation'])
            counts['length_stop']+=answer['finish_reason']=='length'
            counts['reasoning_content']+=bool(answer['message'].get('reasoning_content'))
            inp=json.loads(base['input'])
            addendum=[]
            if r['pair_id'] in longer:
                second=longer[r['pair_id']]
                second_choice=second['raw_response']['choices'][0]
                counts['supplemental_replies']+=1
                counts['supplemental_length_stop']+=second_choice['finish_reason']=='length'
                counts['supplemental_changed_vs_primary']+=second['replay_verdict']!=v
                counts['supplemental_valid_and_explained']+=second['replay_verdict'] in ('T','F') and bool(second['explanation'])
                addendum=['### Supplemental reply (2,048-token limit)','',block(second_choice['message']['content']),'']
            sections.extend([f"## {r['subject']} · {r['pair_id'][:12]}","",f"Original verdict **{old}** · Ground truth **{truth}** · Explanation replay **{v}**",'',
                             f"Pair ID `{r['pair_id']}`",'', '### Primary reply (384-token limit)','',block(content),'',*addendum,
                             '<details><summary>Function inputs and identifiers</summary>','',
                             'Source ID','',block(base['source_id']),'','Bundle ID','',block(base['bundle_id']),'',
                             'Source function','',block(inp['source_function'],'javascript'),'','Minified source function','',block(inp['minified_source_function'],'javascript'),'',
                             'Bundled function','',block(inp['bundled_function'],'javascript'),'','</details>',''])
        summary[kind]={'pairs':expected,**dict(counts)}
        title='False positives' if kind=='FP' else 'False negatives'
        (ROOT/(kind+'-explanations.md')).write_text('\n'.join(['# '+title,'',f"{expected} distinct pairs. T denotes a match and F denotes a nonmatch. Each entry contains the model’s unedited reply to the explanation prompt.",'',*sections]))
    (ROOT/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary))
if __name__=='__main__':main()
