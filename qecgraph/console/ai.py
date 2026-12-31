"""Explicit, release-pinned Codex jobs for individual papers in the main library."""
from __future__ import annotations

from shutil import which

from ..llm.config import AIConfigError, load_ai_config
from ..workspace import AI_EXTRACTION_SKILLS, Workspace, _ai_complete


def settings(root):
    try:
        config = load_ai_config(root)
        selected = config.selected
    except AIConfigError:
        return {'provider': None, 'model': None, 'ready': False, 'reason': 'Check the workspace AI configuration.'}
    reason = ''
    if config.provider != 'codex' or config.model != 'gpt-6.2-sol':
        reason = 'Select the Codex provider and model gpt-6.2-sol in qecgraph.toml.'
    elif not config.enabled or not config.allow_source_upload or not config.extract_proposals:
        reason = 'AI extraction or source upload is disabled in qecgraph.toml.'
    elif not selected.command or not which(selected.command):
        reason = 'Codex CLI not found. Check the configured command.'
    return {'provider': config.provider, 'model': config.model, 'ready': not reason, 'reason': reason}


def paper_progress(root, state, version):
    snapshot = state['versions'].get(version, {}).get('snapshot_id')
    # Multiple archives can represent one source. Only use an exact active
    # binding, and keep the chosen archive stable across requests.
    for digest, material in sorted(state.get('materials', {}).items()):
        if (snapshot and material.get('source_version_id') == version
                and material.get('source_snapshot_id') == snapshot
                and material.get('processing_completed') and not material.get('source_version_conflict')):
            outcome = Workspace(root)._current_ai_outcome(material)
            completed = {row['skill'] for row in outcome['written']}
            completed.difference_update(error.get('skill') for error in outcome.get('errors', ()))
            skills = [name for name in AI_EXTRACTION_SKILLS if name in completed]
            return {'sha256': digest, 'completed': len(skills), 'total': len(AI_EXTRACTION_SKILLS),
                    'complete': _ai_complete(outcome), 'skills': skills}
    return None


def enqueue(ledger, library, body, timestamp):
    if set(body) != {'kind', 'dataset', 'release', 'sha256'} or body['dataset'] != 'main':
        raise ValueError('Select one paper from the main library')
    if not library or library.release != body['release'] or not isinstance(body['sha256'], str):
        raise ValueError('Reload the paper to use the current release')
    root = ledger.ingest.workspace
    config = settings(root)
    if not config['ready']:
        raise ValueError(config['reason'])
    state = library.session.state
    version = state.get('materials', {}).get(body['sha256'], {}).get('source_version_id')
    paper = library.session.knowledge.papers.get(version)
    progress = paper_progress(root, state, version) if paper else None
    if not progress or progress['sha256'] != body['sha256']:
        raise ValueError('Select a processed paper in the current main library')
    if progress['complete']:
        raise ValueError('All AI extraction tasks for this paper are already complete')
    with ledger.connect(write=True) as db:
        if db.execute("SELECT 1 FROM jobs WHERE state IN ('queued','running','pausing') LIMIT 1").fetchone():
            raise ValueError('Wait for the active task to finish, then reload the paper')
        job = db.execute("""INSERT INTO jobs(scope,kind,created,changed,state,cap,phase,release,current)
                            VALUES('ai','ai',?,?,'queued',1,'ai',?,?)""",
                         (timestamp, timestamp, library.release, paper['title'])).lastrowid
        db.execute("""INSERT INTO items(job,paper,title,sha256,release,source_version_id,phase,registered,readable)
                      VALUES(?,?,?,?,?,?,'ai',1,1)""",
                   (job, version, paper['title'], body['sha256'], library.release, version))
    ledger.wake.set()
    return job


def run(ledger, job):
    with ledger.connect() as db:
        digest, = db.execute('SELECT sha256 FROM items WHERE job=?', (job['id'],)).fetchone()
    workspace = Workspace(ledger.ingest.workspace)
    release = job['release']
    try:
        result = workspace.extract_registered_ai(digest, expected_release=release)
        status, release = result['status'], result['release_id']
        message = f"Codex gpt-6.2-sol · {result['completed']}/{result['total']} extraction tasks complete."
        if result['errors']:
            message += ' ' + ' '.join(result['errors'])
    except Exception:
        # Do not persist provider output, paths or exception text in the ledger.
        status = 'failed'
        config = settings(workspace.root)
        message = config['reason'] or 'AI extraction failed. Check Codex login and reload the paper before retrying.'
        if workspace.registry.read(verify=False)[1] != release:
            message = 'The main release changed. Reload the paper before retrying.'
    return status, release, message
