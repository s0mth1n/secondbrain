#!/usr/bin/env python3
"""Run a local synthetic evidence-retrieval check, never a generated-answer benchmark.

Only an original fixture is read; all indexing happens in a fresh temporary vault.
No user vault, personal transcript, remote service, model, or API key is accessed.
The fixture intentionally labels current/history policy separately from evidence
coverage. Scores do not establish general recall quality or benchmark parity.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

EXEC = Path(__file__).resolve().parent
DEFAULT_FIXTURE = EXEC.parent / 'tests' / 'fixtures' / 'memory_eval.json'


def excerpt_evidence(labels, snippets):
    """Exact, case-sensitive labeled text in the delivered excerpt of its source.

    Titles, other sources and full notes cannot satisfy an excerpt label.
    This does not judge entailment, correctness or generated answers.
    """
    missing = []
    count = 0
    for path, fragments in labels.items():
        if not isinstance(fragments, list) or not all(isinstance(x, str) and x for x in fragments):
            raise ValueError('expected_excerpts values must be lists of nonempty strings')
        for text in fragments:
            count += 1
            if text not in snippets.get(path, ''):
                missing.append({'path': path, 'text': text})
    return {'excerpt_label_count': count, 'missing_excerpt_evidence': missing,
            'excerpt_evidence_recall': (count - len(missing)) / count if count else None}


def summarize_relevance(results):
    """Fixture-labeled path metrics, never answerability or model accuracy.

    Precision is macro-averaged over positive cases; an empty retrieval scores
    zero. Extra paths are unlabeled by this fixture, not proved irrelevant.
    No-evidence cases are separate and never enter positive precision/recall.
    """
    positives = [r for r in results if r['expected_path_count'] > 0]
    negatives = [r for r in results if r['expects_empty']]
    false_returns = sum(r['returned_path_count'] > 0 for r in negatives)
    return {
        'positive_cases': len(positives),
        'positive_mean_labeled_precision_at_3': (
            sum(r['labeled_precision_at_3'] for r in positives) / len(positives)
            if positives else None),
        'positive_unlabeled_extra_paths': sum(len(r['unlabeled_extra_paths']) for r in positives),
        'no_evidence_cases': len(negatives),
        'no_evidence_false_return_cases': false_returns,
        'no_evidence_false_return_rate': false_returns / len(negatives) if negatives else None,
        'excerpt_labeled_cases': sum(r.get('excerpt_label_count', 0) > 0 for r in results),
        'excerpt_label_count': sum(r.get('excerpt_label_count', 0) for r in results),
        'missing_excerpt_labels': sum(len(r.get('missing_excerpt_evidence', [])) for r in results),
    }


def evaluate(fixture_path=DEFAULT_FIXTURE, *, recall_require_prose_match=False):
    if type(recall_require_prose_match) is not bool:
        raise ValueError('recall_require_prose_match must be bool')
    data = json.loads(Path(fixture_path).read_text(encoding='utf-8'))
    spec = importlib.util.spec_from_file_location('sb_eval_harness', EXEC / 'harness.py')
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)
    results = []
    with tempfile.TemporaryDirectory(prefix='sb-memory-eval-') as tmp:
        vault = Path(tmp)
        (vault / 'INDEX.md').write_text('# Synthetic evaluation only\n')
        for n in data['notes']:
            path = (vault / n['path']).resolve()
            path.relative_to(vault)  # fixture cannot write outside the disposable vault
            path.parent.mkdir(parents=True, exist_ok=True)
            text = ('---\ntype: Concept\ntitle: ' + json.dumps(n['title'], ensure_ascii=False)
                    + '\nwiki_key: ' + n['id'] + '\ntruth_state: ' + n['truth_state']
                    + '\nstale_after: ' + n['stale_after'] + '\n---\n# ' + n['title']
                    + '\n' + n['body'] + '\n')
            path.write_text(text, encoding='utf-8')
        env = {**os.environ, 'SECOND_BRAIN_DIR': str(vault)}
        proc = subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(vault)],
                              text=True, capture_output=True, env=env, timeout=30)
        if proc.returncode:
            raise RuntimeError('synthetic fixture index build failed: ' + proc.stderr[:300])
        # Force fixture policy defaults, independently of caller kill-switch env vars.
        cfg = dict(harness.DEFAULTS)
        cfg['recall_limit'] = 3
        cfg['recall_require_prose_match'] = recall_require_prose_match
        for c in data['cases']:
            if c['surface'] == 'recall':
                context = harness.recall(str(vault), c['query'], cfg)
                paths = re.findall(r'\[([^\]\n]+\.md)\]', context)
                snippets = {m.group(1): m.group(2) or '' for m in re.finditer(
                    r'^.*\[([^\]\n]+\.md)\] \([^)\n]*\)(?:: (.*))?$', context, re.MULTILINE)}
            else:
                cmd = ['bash', str(EXEC / 'search-fts.sh'), '--query', c['query'], '--format', 'json',
                       '--limit', '3', '--status', c['status'] or 'all']
                proc = subprocess.run(cmd, text=True, capture_output=True, env=env, timeout=15)
                if proc.returncode:
                    raise RuntimeError('synthetic search failed: ' + proc.stderr[:300])
                rows = json.loads(proc.stdout)
                paths = [r['path'] for r in rows]
                context = proc.stdout
                snippets = {r['path']: r.get('excerpt') or '' for r in rows}
            excerpt = excerpt_evidence(c.get('expected_excerpts', {}), snippets)
            expected, returned = set(c['expected_paths']), set(paths)
            forbidden = sorted(returned.intersection(c['forbidden_paths']))
            missing = sorted(expected - returned)
            warnings = [text for text in c['required_text'] if text not in context]
            empty_ok = not c['expect_empty'] or not paths
            results.append({'id': c['id'], 'surface': c['surface'], 'returned_paths': paths,
                            'expected_path_count': len(expected), 'returned_path_count': len(returned),
                            'expects_empty': bool(c['expect_empty']),
                            'unlabeled_extra_paths': sorted(returned - expected) if expected else [],
                            'labeled_precision_at_3': (len(expected & returned) / len(returned)
                                                       if returned else 0.0) if expected else None,
                            'missing_evidence': missing, 'forbidden_returned': forbidden,
                            'missing_labels': warnings, 'empty_ok': empty_ok,
                            'evidence_recall_at_3': len(expected & returned) / len(expected)
                            if expected else None,
                            'passed': not (missing or forbidden or warnings or excerpt['missing_excerpt_evidence'])
                            and empty_ok, **excerpt})
    positives = [r['evidence_recall_at_3'] for r in results if r['evidence_recall_at_3'] is not None]
    return {'recall_require_prose_match': recall_require_prose_match,
            'fixture_version': data['version'],
            'fixture_sha256': hashlib.sha256(Path(fixture_path).read_bytes()).hexdigest(),
            'scope': data['purpose'], 'top_k': 3,
            'cases': len(results), 'passed': sum(r['passed'] for r in results),
            'evidence_recall_at_3': sum(positives) / len(positives) if positives else None,
            'forbidden_returns': sum(len(r['forbidden_returned']) for r in results),
            'missing_warning_labels': sum(len(r['missing_labels']) for r in results),
            'results': results, **summarize_relevance(results)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture', type=Path, default=DEFAULT_FIXTURE)
    ap.add_argument('--recall-require-prose-match', action='store_true',
                    help='Evaluate opt-in automatic recall gate; explicit search is unchanged')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    result = evaluate(args.fixture, recall_require_prose_match=args.recall_require_prose_match)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print('Synthetic retrieval policy only, not answer accuracy or benchmark parity.')
        print('Automatic recall prose gate: ' +
              ('on' if result['recall_require_prose_match'] else 'off'))
        recall = result['evidence_recall_at_3']
        recall_text = f'{recall:.3f}' if recall is not None else 'n/a'
        print(f"{result['passed']}/{result['cases']} cases; evidence recall@3="
              f"{recall_text}; forbidden returns={result['forbidden_returns']}; "
              f"missing warning labels={result['missing_warning_labels']}")
        precision = result['positive_mean_labeled_precision_at_3']
        precision_text = f'{precision:.3f}' if precision is not None else 'n/a'
        print(f"Positive fixture-labeled precision@3={precision_text}; "
              f"unlabeled extra paths={result['positive_unlabeled_extra_paths']}; "
              f"no-evidence false returns={result['no_evidence_false_return_cases']}/"
              f"{result['no_evidence_cases']}; missing excerpt labels="
              f"{result['missing_excerpt_labels']}/{result['excerpt_label_count']}")
        for r in result['results']:
            if not r['passed']:
                print(f"FAIL {r['id']}: missing={r['missing_evidence']} "
                      f"forbidden={r['forbidden_returned']} labels={r['missing_labels']} "
                      f"empty_ok={r['empty_ok']} excerpt_labels={r['missing_excerpt_evidence']}")
    return 0 if result['passed'] == result['cases'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
