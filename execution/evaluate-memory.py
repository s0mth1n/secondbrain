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


def evaluate(fixture_path=DEFAULT_FIXTURE):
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
        for c in data['cases']:
            if c['surface'] == 'recall':
                context = harness.recall(str(vault), c['query'], cfg)
                paths = re.findall(r'\[([^\]\n]+\.md)\]', context)
            else:
                cmd = ['bash', str(EXEC / 'search-fts.sh'), c['query'], '--format', 'json',
                       '--limit', '3', '--status', c['status'] or 'all']
                proc = subprocess.run(cmd, text=True, capture_output=True, env=env, timeout=15)
                if proc.returncode:
                    raise RuntimeError('synthetic search failed: ' + proc.stderr[:300])
                rows = json.loads(proc.stdout)
                paths = [r['path'] for r in rows]
                context = proc.stdout
            expected, returned = set(c['expected_paths']), set(paths)
            forbidden = sorted(returned.intersection(c['forbidden_paths']))
            missing = sorted(expected - returned)
            warnings = [text for text in c['required_text'] if text not in context]
            empty_ok = not c['expect_empty'] or not paths
            results.append({'id': c['id'], 'surface': c['surface'], 'returned_paths': paths,
                            'missing_evidence': missing, 'forbidden_returned': forbidden,
                            'missing_labels': warnings, 'empty_ok': empty_ok,
                            'evidence_recall_at_3': len(expected & returned) / len(expected)
                            if expected else None,
                            'passed': not (missing or forbidden or warnings) and empty_ok})
    positives = [r['evidence_recall_at_3'] for r in results if r['evidence_recall_at_3'] is not None]
    return {'fixture_version': data['version'],
            'fixture_sha256': hashlib.sha256(Path(fixture_path).read_bytes()).hexdigest(),
            'scope': data['purpose'], 'top_k': 3,
            'cases': len(results), 'passed': sum(r['passed'] for r in results),
            'evidence_recall_at_3': sum(positives) / len(positives) if positives else None,
            'forbidden_returns': sum(len(r['forbidden_returned']) for r in results),
            'missing_warning_labels': sum(len(r['missing_labels']) for r in results),
            'results': results}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture', type=Path, default=DEFAULT_FIXTURE)
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    result = evaluate(args.fixture)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print('Synthetic retrieval policy only, not answer accuracy or benchmark parity.')
        print(f"{result['passed']}/{result['cases']} cases; evidence recall@3="
              f"{result['evidence_recall_at_3']:.3f}; forbidden returns={result['forbidden_returns']}; "
              f"missing warning labels={result['missing_warning_labels']}")
        for r in result['results']:
            if not r['passed']:
                print(f"FAIL {r['id']}: missing={r['missing_evidence']} "
                      f"forbidden={r['forbidden_returned']} labels={r['missing_labels']} "
                      f"empty_ok={r['empty_ok']}")
    return 0 if result['passed'] == result['cases'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
