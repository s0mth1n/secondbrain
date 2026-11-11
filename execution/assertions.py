#!/usr/bin/env python3
"""Explicit reviewed assertions. No automatic extraction, truth or recall.

Canonical .assertions JSON events are API-append-only, not tamper-proof. Source
quotes prove byte-bound text presence, not identity, entailment or world truth.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid
import unicodedata
import store

MAX_EVENTS = 10000
MAX_EVENT_BYTES = 65536
MAX_QUOTE = 8000


def instant(value):
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})',value):
        raise ValueError('timestamp must be RFC3339 text or null')
    try:
        parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('invalid RFC3339 timestamp') from None
    if parsed.tzinfo is None:
        raise ValueError('timestamp requires timezone')
    return parsed.astimezone(dt.timezone.utc).isoformat(timespec='microseconds')


def text(value, name, maximum=512):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f'{name} must be nonempty text <= {maximum} characters')
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def root(vault, create=False):
    vault = Path(vault).resolve()
    path = vault / '.assertions'
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError('assertion directory is not a regular directory')
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
        path.chmod(0o700)
        fd=os.open(vault,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    return path


def source_bytes(vault, path):
    if not isinstance(path, str) or not path.startswith('brain/') or not path.endswith('.md'):
        raise ValueError('source must be a curated brain Markdown path')
    parts = Path(path).parts
    if any(p in ('.', '..') or p.startswith('.') for p in parts):
        raise ValueError('unsafe source path')
    current = Path(vault).resolve()
    for part in parts:
        current = current / part
        if current.is_symlink():
            raise ValueError('symlink source path refused')
    current.resolve().relative_to(Path(vault).resolve())
    fd = os.open(current, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('source is not regular')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            return stream.read()
    finally:
        os.close(fd)


def evidence(vault, source_path, quote, start_char=None, expected_revision=None):
    """Prepare exact selected source evidence, read-only. Never infer a claim.

    Raw UTF-8 character offsets retain CRLF. Repeated quotes need an explicit
    offset; a failed source read never returns a made-up evidence object.
    """
    text(quote, 'quote', MAX_QUOTE)
    if start_char is not None and (type(start_char) is not int or start_char < 0):
        raise ValueError('start_char must be a nonnegative integer')
    if expected_revision is not None and (not isinstance(expected_revision, str) or not re.fullmatch('[0-9a-f]{16}', expected_revision)):
        raise ValueError('expected_revision must be exactly 16 lowercase hex characters from memory_read')
    vault = store.vault_root(vault)
    # Unlike get/write, evidence preparation creates no sidecar/lock/directory.
    # Its one byte snapshot is rechecked by the separate reviewed write.
    raw = source_bytes(vault, source_path)
    digest = hashlib.sha256(raw).hexdigest()
    if expected_revision is not None and digest[:16] != expected_revision:
        raise ValueError('source context revision changed since memory_read; reread and review the full context before preparing evidence')
    decoded = raw.decode('utf-8')
    if start_char is None:
        first = decoded.find(quote)
        if first < 0:
            raise ValueError('exact quote not found in raw source text')
        if decoded.find(quote, first + 1) >= 0:
            raise ValueError('quote is ambiguous; provide exact start_char')
        start_char = first
    if decoded[start_char:start_char + len(quote)] != quote:
        raise ValueError('quote does not match explicit start_char')
    return {'source_path': source_path, 'source_sha256': digest,
            'start_char': start_char, 'end_char': start_char + len(quote), 'quote': quote}


def normalize_payload(op, payload):
    if not isinstance(payload, dict):
        raise ValueError('payload must be an object')
    p = dict(payload)
    fields = {
        'subject': {'label'},
        'assert': {'subject_id', 'predicate', 'value', 'object_id', 'source_path', 'source_sha256',
                   'start_char', 'end_char', 'quote', 'claim_kind', 'scope', 'observed_at',
                   'valid_from', 'valid_to', 'revalidates'},
        'retract': {'assertion_id', 'reason'},
    }
    if op not in fields or set(p) - fields[op]:
        raise ValueError('unknown operation or payload field')
    if op == 'subject':
        text(p.get('label'), 'label')
    elif op == 'retract':
        text(p.get('assertion_id'), 'assertion_id'); text(p.get('reason'), 'reason', 2000)
    else:
        text(p.get('subject_id'), 'subject_id')
        if not re.fullmatch(r'[a-z][a-z0-9_.-]{0,79}', p.get('predicate', '')):
            raise ValueError('predicate must be a safe lowercase identifier')
        if ('value' in p) == ('object_id' in p):
            raise ValueError('exactly one scalar value or object_id is required')
        if 'value' in p:
            if type(p['value']) not in (str, bool, int, float) or len(canonical(p['value'])) > 2000:
                raise ValueError('value must be a finite bounded JSON scalar')
        else:
            text(p['object_id'], 'object_id')
        if p.get('claim_kind') not in ('observation', 'reported_claim', 'plan'):
            raise ValueError('explicit claim_kind required')
        p.setdefault('scope', '')
        if not isinstance(p['scope'], str) or len(p['scope']) > 1000:
            raise ValueError('scope must be bounded text')
        for name in ('observed_at', 'valid_from', 'valid_to'):
            p[name] = instant(p.get(name))
        if p['valid_from'] and p['valid_to'] and p['valid_from'] >= p['valid_to']:
            raise ValueError('validity must be nonempty [from,to)')
        if not re.fullmatch('[0-9a-f]{64}', p.get('source_sha256', '')):
            raise ValueError('full source SHA256 required')
        source_path = text(p.get('source_path'), 'source_path', 1024)
        if not source_path.startswith('brain/') or not source_path.endswith('.md') or any(x.startswith('.') for x in Path(source_path).parts):
            raise ValueError('unsafe canonical source path')
        text(p.get('quote'), 'quote', MAX_QUOTE)
        if type(p.get('start_char')) is not int or type(p.get('end_char')) is not int:
            raise ValueError('integer Unicode character offsets required')
        if not 0 <= p['start_char'] < p['end_char'] or p['end_char'] - p['start_char'] != len(p['quote']):
            raise ValueError('invalid quote offsets')
        if 'revalidates' in p:
            text(p['revalidates'], 'revalidates')
    canonical(p)
    return p


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result: raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def load(vault):
    directory = root(vault)
    if not directory.exists():
        return []
    files = sorted(directory.iterdir())
    # Only owned temporary files are ignored, never arbitrary unknown files.
    files = [p for p in files if not p.name.startswith('.pending-')]
    if len(files) > MAX_EVENTS:
        raise ValueError('event limit exceeded; no partial replay')
    events = []
    for path in files:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_EVENT_BYTES:
            raise ValueError(f'unsafe event file: {path.name}')
        try:
            e = json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique_object)
            expected = {'schema_version', 'id', 'op', 'request_id', 'actor', 'recorded_at', 'payload'}
            if not isinstance(e, dict) or set(e) != expected or type(e['schema_version']) is not int or e['schema_version'] != 1:
                raise ValueError('schema')
            if not re.fullmatch(r'[0-9a-f]{32}', e['id']) or path.name != f"{e['id']}.json":
                raise ValueError('id/filename')
            text(e['request_id'], 'request_id'); text(e['actor'], 'actor')
            if not isinstance(e['recorded_at'], str) or instant(e['recorded_at']) != e['recorded_at']:
                raise ValueError('timestamp')
            if normalize_payload(e['op'], e['payload']) != e['payload']:
                raise ValueError('noncanonical payload')
        except (ValueError, TypeError, KeyError, UnicodeError) as exc:
            raise ValueError(f'invalid event {path.name}: {exc}') from exc
        events.append(e)
    ids = {}; requests = set()
    for e in events:
        if e['id'] in ids or e['request_id'] in requests:
            raise ValueError('duplicate event ID or request ID')
        ids[e['id']] = e; requests.add(e['request_id'])
    for e in events:
        p = e['payload']
        if e['op'] == 'assert':
            for key in ('subject_id', 'object_id'):
                if key in p and (p[key] not in ids or ids[p[key]]['op'] != 'subject'):
                    raise ValueError('assertion references unknown subject')
            visited = {e['id']}; current = e
            while 'revalidates' in current['payload']:
                ref = current['payload']['revalidates']
                if ref not in ids or ids[ref]['op'] != 'assert' or ref in visited:
                    raise ValueError('invalid or cyclic revalidation reference')
                if ids[ref]['payload']['subject_id'] != p['subject_id']:
                    raise ValueError('revalidation changes subject identity')
                visited.add(ref); current = ids[ref]
        if e['op'] == 'retract' and (p['assertion_id'] not in ids or ids[p['assertion_id']]['op'] != 'assert'):
            raise ValueError('retraction references unknown assertion')
    return events


def write(vault, op, payload, request_id, actor):
    vault = store.vault_root(vault)
    text(request_id, 'request_id'); text(actor, 'actor')
    p = normalize_payload(op, payload)
    with store.write_lock(vault):
        events = load(vault)
        for e in events:
            if e['request_id'] == request_id:
                if canonical([e['op'], e['payload'], e['actor']]) != canonical([op, p, actor]):
                    raise ValueError('request ID already used for different content')
                try:
                    directory = root(vault)
                    dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                    try:
                        os.fsync(dfd)
                    finally:
                        os.close(dfd)
                except OSError as exc:
                    raise RuntimeError(f'event {e["id"]} already published; durability retry failed; retry SAME request_id') from exc
                return {'event': e, 'idempotent': True}
        if len(events) >= MAX_EVENTS:
            raise ValueError('event limit reached')
        ids = {e['id']: e for e in events}
        if op == 'assert':
            for key in ('subject_id', 'object_id'):
                if key in p and (p[key] not in ids or ids[p[key]]['op'] != 'subject'):
                    raise ValueError('exact registered subject ID required')
            if 'revalidates' in p and (p['revalidates'] not in ids or ids[p['revalidates']]['op'] != 'assert'):
                raise ValueError('unknown revalidated assertion')
            if 'revalidates' in p and ids[p['revalidates']]['payload']['subject_id'] != p['subject_id']:
                raise ValueError('revalidation changes subject identity')
            raw = source_bytes(vault, p['source_path'])
            if hashlib.sha256(raw).hexdigest() != p['source_sha256']:
                raise ValueError('source revision changed')
            decoded = raw.decode('utf-8')
            if decoded[p['start_char']:p['end_char']] != p['quote']:
                raise ValueError('source quote does not match offsets')
        if op == 'retract' and (p['assertion_id'] not in ids or ids[p['assertion_id']]['op'] != 'assert'):
            raise ValueError('unknown assertion')
        wall = dt.datetime.now(dt.timezone.utc).isoformat(timespec='microseconds')
        event = {'schema_version': 1, 'id': uuid.uuid4().hex,
                 'op': op, 'request_id': request_id, 'actor': actor, 'recorded_at': wall, 'payload': p}
        raw = (canonical(event)+'\n').encode()
        if len(raw) > MAX_EVENT_BYTES:
            raise ValueError('event too large')
        directory = root(vault, create=True)
        fd, tmp = tempfile.mkstemp(prefix='.pending-', dir=directory)
        final = directory / f"{event['id']}.json"
        published = False
        try:
            with os.fdopen(fd, 'wb') as out:
                out.write(raw); out.flush(); os.fsync(out.fileno())
            os.link(tmp, final)  # No overwrite, even on an unexpected collision.
            published = True
            dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except OSError as exc:
            if published:
                raise RuntimeError(f'event {event["id"]} published but durability unconfirmed; retry SAME request_id') from exc
            raise
        finally:
            try:
                if os.path.exists(tmp): os.unlink(tmp)
            except OSError as exc:
                if published:
                    raise RuntimeError(f'event {event["id"]} published; pending cleanup failed; retry SAME request_id') from exc
                raise
        return {'event': event, 'idempotent': False}


def validity(p, at):
    if at is None: return 'not_requested'
    low, high = p['valid_from'], p['valid_to']
    if (low and at < low) or (high and at >= high): return 'known_outside'
    return 'known_inside' if low and high else 'unknown'


def checked_row(vault, event, retracted, at):
    """Shared current source/retirement/time view; matching source is not truth."""
    row = dict(event)
    if event['op'] == 'assert':
        p = event['payload']; state = 'match'
        try:
            current = source_bytes(vault, p['source_path'])
            if hashlib.sha256(current).hexdigest() != p['source_sha256']:
                state = 'changed'
        except FileNotFoundError: state = 'missing'
        except ValueError: state = 'unsafe'
        except OSError: state = 'unreadable'
        row.update(source_integrity=state, retracted=event['id'] in retracted,
                   validity=validity(p, at),
                   support_status='needs_review' if state != 'match' else 'source_match_not_truth')
    row['quote_truncated'] = False
    return row


def output_limits(limit, max_bytes, offset, maximum=64000):
    if type(limit) is not int or not 1 <= limit <= 200 or type(max_bytes) is not int or not 1 <= max_bytes <= maximum or type(offset) is not int or offset < 0:
        raise ValueError('invalid output limits')


def page_rows(rows, limit, max_bytes, offset):
    page = []; used = 0
    for row in rows[offset:]:
        size = len(canonical(row).encode('utf-8'))
        if len(page) >= limit or used + size > max_bytes:
            break
        page.append(row); used += size
    truncated = offset + len(page) < len(rows)
    return {'records': page, 'total_matching': len(rows), 'truncated': truncated,
            'complete': not truncated, 'next_offset': offset + len(page) if truncated else None,
            'record_byte_budget': max_bytes, 'offset': offset,
            'page_blocked_by_record_bytes': truncated and not page,
            'source_integrity_checked_at': dt.datetime.now(dt.timezone.utc).isoformat(),
            'semantic_conflict': 'not_assessed',
            'warning': 'Lexical discovery of reviewed claims and copied source text, not verified identity, entailment or world truth. Inspect every status. All statuses included by default.'}


def lexical_tokens(value):
    # Unicode word sequences, excluding underscore; no stemming/semantic expansion.
    return re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', value).casefold())


def search(vault, query, subject_id=None, predicate=None, valid_at=None,
           retraction='all', integrity='all', validity_filter='all',
           limit=50, max_bytes=16000, offset=0):
    """Explicit all-token lexical discovery; never automatic recall or inference."""
    text(query, 'query', 512)
    terms = sorted(set(lexical_tokens(query)))
    if not terms or len(terms) > 32:
        raise ValueError('query requires 1..32 distinct Unicode word tokens')
    output_limits(limit, max_bytes, offset, maximum=131072)
    if retraction not in ('all', 'unretracted', 'retracted') or integrity not in ('all', 'match', 'needs_review') or validity_filter not in ('all', 'known_inside', 'known_outside', 'unknown'):
        raise ValueError('invalid search status filter')
    at = instant(valid_at)
    if validity_filter != 'all' and at is None:
        raise ValueError('validity_filter requires explicit valid_at')
    if predicate is not None and (not isinstance(predicate, str) or not re.fullmatch(r'[a-z][a-z0-9_.-]{0,79}', predicate)):
        raise ValueError('predicate must be an exact safe lowercase identifier')
    vault = store.vault_root(vault)
    with store.write_lock(vault):
        events = load(vault)  # validate whole set before filtering or paging
        subjects = {e['id']: e['payload']['label'] for e in events if e['op'] == 'subject'}
        if subject_id is not None and subject_id not in subjects:
            raise ValueError('exact registered subject ID required')
        retracted = {e['payload']['assertion_id'] for e in events if e['op'] == 'retract'}
        rows = []
        for event in events:
            if event['op'] != 'assert': continue
            p = event['payload']
            if subject_id is not None and p['subject_id'] != subject_id: continue
            if predicate is not None and p['predicate'] != predicate: continue
            fields = {'subject_label': subjects[p['subject_id']], 'predicate': p['predicate'],
                      'value': canonical(p['value']) if 'value' in p else '',
                      'object_label': subjects.get(p.get('object_id'), ''),
                      'scope': p['scope'], 'quote': p['quote']}
            tokens = {name: set(lexical_tokens(value)) for name, value in fields.items()}
            if not set(terms) <= set().union(*tokens.values()): continue
            row = checked_row(vault, event, retracted, at)
            if retraction != 'all' and row['retracted'] != (retraction == 'retracted'): continue
            if integrity != 'all' and (row['source_integrity'] == 'match') != (integrity == 'match'): continue
            if validity_filter != 'all' and row['validity'] != validity_filter: continue
            matched = sorted(name for name, words in tokens.items() if words.intersection(terms))
            row.update(subject_label=subjects[p['subject_id']],
                       matched_fields=matched, lexical_field_score=len(matched))
            if 'object_id' in p: row['object_label'] = subjects[p['object_id']]
            rows.append(row)
        rows.sort(key=lambda row: (-row['lexical_field_score'], row['id']))
        result = page_rows(rows, limit, max_bytes, offset)
        next_index = offset + len(result['records'])
        required = len(canonical(rows[next_index]).encode('utf-8')) if next_index < len(rows) else None
        result.update(next_record_bytes=required, maximum_record_byte_budget=131072,
                      next_record_exceeds_maximum=required is not None and required > 131072)
        result.update(query_terms=terms, matching='all distinct exact tokens across the six documented fields; NFKC+casefold; no substring, stemming or semantic inference',
                      ordering='number of fields containing any query token descending, then opaque event ID ascending; not confidence or chronology',
                      filters={'retraction': retraction, 'integrity': integrity, 'validity': validity_filter, 'valid_at': at},
                      pagination='not a concurrent snapshot; byte-blocked page reports next_record_bytes; raise max_bytes up to maximum_record_byte_budget. No record is silently skipped.',
                      side_effects='may create .secondbrain/write.lock; no canonical events/index/Git/access log')
        return result


def query(vault, subject_id=None, predicate=None, valid_at=None, limit=50, max_bytes=16000, offset=0):
    output_limits(limit, max_bytes, offset)
    at = instant(valid_at)
    vault = store.vault_root(vault)
    with store.write_lock(vault):
        events = load(vault)
        subjects = [e for e in events if e['op']=='subject']
        if subject_id is None:
            selected = subjects
        else:
            if subject_id not in {e['id'] for e in subjects}: raise ValueError('exact registered subject ID required')
            selected = [e for e in events if e['op']=='assert' and e['payload']['subject_id']==subject_id
                        and (predicate is None or e['payload']['predicate']==predicate)]
        retracted = {e['payload']['assertion_id'] for e in events if e['op']=='retract'}
        rows=[];used=0;truncated=False
        value_groups={}
        for event in selected:
            if event['op']=='assert' and event['id'] not in retracted:
                payload=event['payload']
                value_groups.setdefault(payload['predicate'],set()).add(canonical({'value':payload.get('value'),'object_id':payload.get('object_id')}))
        selected.sort(key=lambda e:e['id'])
        for e in selected:
            row=checked_row(vault,e,retracted,at)
            if selected.index(e) < offset: continue
            size=len(canonical(row).encode('utf-8'))
            if len(rows)>=limit or used+size>max_bytes:truncated=True;break
            rows.append(row);used+=size
        return {'records':rows,'total_matching':len(selected),'truncated':truncated,'complete':not truncated,
                'next_offset':offset+len(rows) if truncated else None,
                'record_byte_budget':max_bytes,'offset':offset,
                'multiple_values':any(len(values)>1 for values in value_groups.values()),'multiple_value_predicates':sorted(k for k,v in value_groups.items() if len(v)>1),'semantic_conflict':'not_assessed',
                'source_integrity_checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),
                'ordering':'opaque ID pagination, not chronological; recorded_at is audit-only',
                'warning':'Reviewed claims and copied source text, not verified identity, entailment or world truth.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--vault')
    parser.add_argument('operation',choices=['subject','assert','retract','get','validate','evidence','search'])
    parser.add_argument('--json-input',default='{}',help='JSON object; use stdin with -')
    args=parser.parse_args();import sys
    p=json.loads(sys.stdin.read() if args.json_input=='-' else args.json_input)
    vault=store.vault_root(args.vault)
    if args.operation=='evidence':result=evidence(vault,**p)
    elif args.operation=='get':result=query(vault,**p)
    elif args.operation=='search':result=search(vault,**p)
    elif args.operation=='validate':
        with store.write_lock(vault):result={'valid':True,'events':len(load(vault)),'authenticity':'not_verified'}
    else:result=write(vault,args.operation,p.pop('payload'),p.pop('request_id'),p.pop('actor'))
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))

if __name__=='__main__':main()
