"""Small presentation helpers for evidence-backed investigations."""
from pathlib import Path


def source_names(paths):
    """Display file names without exposing server-side temporary paths."""
    return [Path(path).name for path in paths]


def evidence_roles(chain):
    """Label only events explicitly selected by the classifier, not causal claims."""
    roles = {}
    for item in chain.precursors:
        roles[item['example_event_id']] = 'Earlier pattern'
    for item in chain.symptoms:
        roles[item['example_event_id']] = 'Later pattern'
    for event in chain.contributing:
        roles[event.event_id] = 'Related event'
    for event in chain.transitions:
        roles[event.event_id] = 'State change'
    if chain.trigger:
        roles[chain.trigger.event_id] = 'Candidate event'
    return roles


def suggested_checks(failure_class):
    """Offer read-only checks, explicitly separate from evidence and remediation."""
    specific = {
        'DB_CONN': 'Check connection pool usage and database connection limits during the displayed window.',
        'TIMEOUT': 'Inspect latency and availability of the dependency involved in the timeout.',
        'OOM': 'Inspect memory pressure and recent allocation changes during the displayed window.',
        'THREAD_POOL': 'Inspect worker utilization and queue depth during the displayed window.',
        'DISK': 'Inspect available disk space and I/O errors on the affected host.',
    }
    return [specific.get(failure_class, 'Inspect the selected component and its dependencies during the displayed window.'),
            'Compare recent deployments or configuration changes with the event timestamps.',
            'Check metrics and traces for corroborating or conflicting evidence.']
