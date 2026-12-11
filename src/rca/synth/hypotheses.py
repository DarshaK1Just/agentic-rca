"""Transparent candidate ranking, deliberately separate from proof of causality.

Rule points are uncalibrated retrieval preferences, not confidence percentages.
Candidates are restricted to the caller's tenant/time scope. No model can certify
or manufacture supporting observations here.
"""
from __future__ import annotations

from datetime import datetime
from typing import Callable

from rca.store.schema import EvidenceRow


def _time(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00')).replace(tzinfo=None)
    except (ValueError, TypeError):
        return None


def rank_hypotheses(candidates: list[EvidenceRow], transitions: list[EvidenceRow],
                    effects: list[EvidenceRow], classify: Callable[[EvidenceRow], str]) -> list[dict]:
    ranked = []
    for event in candidates:
        reasons = [f'Observed {event.level} event {event.event_id}; selected template occurs {event.occurrences} time(s) in scope.']
        contradictions = []
        related_ids = []
        earlier_ids = []
        gaps = ['No independent metric, trace or deployment evidence was evaluated.',
                'A log signature and temporal proximity do not establish a causal dependency.']
        score = {'FATAL': 28, 'ERROR': 20, 'WARN': 8}.get(event.level, 0)
        mechanism = classify(event)
        if mechanism != 'UNKNOWN':
            score += 12
            reasons.append(f'Message matches the {mechanism} rule signature; the mechanism still needs verification.')
        else:
            gaps.append('No recognized failure-mechanism signature.')
        if event.stack_trace:
            score += 6
            reasons.append('The source event contains a stack trace for local inspection.')
        stamp = _time(event.ts)
        observed_effects = [e for e in transitions + effects if _time(e.ts) is not None]
        if stamp and observed_effects:
            deltas = [(_time(e.ts) - stamp).total_seconds() for e in observed_effects]
            related_ids = [e.event_id for e, delta in zip(observed_effects, deltas) if 0 <= delta <= 120]
            earlier_ids = [e.event_id for e, delta in zip(observed_effects, deltas) if delta < 0]
            if any(delta < 0 for delta in deltas):
                score -= 20
                contradictions.append('Candidate occurs after at least one selected state change or error pattern; it cannot explain that earlier observation by time order alone.')
            later = [delta for delta in deltas if 0 <= delta <= 120]
            if later:
                score += 10
                reasons.append(f'A selected state change or error pattern follows within {min(later):.3f} seconds; dependency is unverified.')
                if min(later) <= 5:
                    score += 5
            else:
                gaps.append('No selected state change or repeated error pattern follows within two minutes.')
        else:
            gaps.append('No timed state change or repeated error pattern was available to corroborate ordering.')
        ranked.append(dict(event_id=event.event_id, component=event.component,
            message=event.message, ts=event.ts, failure_class=mechanism,
            score=score, score_basis='Uncalibrated heuristic ranking points; not a probability.',
            reasons=reasons, contradictions=contradictions, evidence_gaps=gaps,
            related_event_ids=related_ids, earlier_event_ids=earlier_ids,
            next_checks=[f'Inspect event {event.event_id} and its surrounding source context.',
                         f'Compare {event.component} metrics, traces and recent changes in the same time scope.',
                         'Seek evidence that could refute this candidate before planning remediation.'],
            status='alternative'))
    ranked.sort(key=lambda item: (-item['score'], item['ts'], item['event_id']))
    if ranked:
        ambiguous = len(ranked) > 1 and ranked[0]['score'] - ranked[1]['score'] <= 3
        if ambiguous:
            top = ranked[0]['score']
            for hypothesis in ranked:
                if top - hypothesis['score'] <= 3:
                    hypothesis['status'] = 'contested'
        elif ranked[0]['score'] >= 20 and not ranked[0]['contradictions']:
            ranked[0]['status'] = 'leading'
        else:
            ranked[0]['status'] = 'insufficient_evidence'
    return ranked
