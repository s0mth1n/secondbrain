"""Host-facing migration must agree with actual read-only distill behavior."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_host_instructions_do_not_direct_legacy_distill_writes():
    instructions = (ROOT / 'AGENTS.md').read_text()
    assert 'distill <file>` is the other sanctioned writer' not in instructions
    assert 'to extract OKF v0.2 knowledge' not in instructions
    assert 'auto-commit atomically' not in instructions
    assert '`sb distill` never writes, stages or commits' in instructions
    assert '`--write` fails closed' in instructions
    assert 'docs/distillation.md' in instructions
    catalog = (ROOT / 'execution/README.md').read_text()
    assert 'Read-only, exact source excerpt preview' in catalog
