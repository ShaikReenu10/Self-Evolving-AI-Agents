from pathlib import Path
from services.patch_service import build_unified_diff, apply_patch_to_repo, revert_patch
from app import app
from models.database_models import db, Repository, BugReport, DebuggingEpisode, PatchProposal

def test_unified_diff_generation():
    orig = "def add(a, b):\n    return a - b\n"
    fixed = "def add(a, b):\n    return a + b\n"
    diff = build_unified_diff(orig, fixed, "math_ops.py")
    assert "--- a/math_ops.py" in diff
    assert "+++ b/math_ops.py" in diff
    assert "-    return a - b" in diff
    assert "+    return a + b" in diff

def test_apply_and_revert_patch(tmp_path):
    target_file = tmp_path / "calculator.py"
    target_file.write_text("def divide(a, b):\n    return a * b\n", encoding="utf-8")

    orig = "def divide(a, b):\n    return a * b\n"
    fixed = "def divide(a, b):\n    return a / b\n"

    success, msg = apply_patch_to_repo(tmp_path, "calculator.py", orig, fixed)
    assert success
    assert (tmp_path / "calculator.py.bak").exists()
    assert "return a / b" in target_file.read_text(encoding="utf-8")

    rev_success, rev_msg = revert_patch(tmp_path, "calculator.py")
    assert rev_success
    assert "return a * b" in target_file.read_text(encoding="utf-8")

def test_debug_page_route():
    client = app.test_client()
    anon = client.get('/debug')
    assert anon.status_code == 302
    assert 'auth_required=1' in anon.headers['Location']

    with client.session_transaction() as sess:
        sess['user_id'] = 1
        sess['username'] = 'admin'
        sess['is_admin'] = True
    res = client.get('/debug')
    assert res.status_code == 200
    assert b"Interactive Debugging" in res.data

def test_patch_apply_and_revert_routes(tmp_path):
    from models.user_db import open_user_session, dispose_all_user_engines
    from app import STRATEGIES, PROMPTS

    user_db_dir = tmp_path / "user_dbs"
    app.config.update(TESTING=True, ALLOW_PATCH_APPLY=True, USER_DB_DIR=user_db_dir)
    client = app.test_client()

    code_file = tmp_path / "calc.py"
    code_file.write_text("def mul(a, b):\n    return a + b\n", encoding="utf-8")
    test_file = tmp_path / "test_calc.py"
    test_file.write_text("import sys; sys.path.insert(0, '.'); from calc import mul\ndef test_mul():\n    assert mul(2, 3) == 6\n", encoding="utf-8")

    try:
        with open_user_session(1, STRATEGIES, PROMPTS, user_db_dir=user_db_dir) as s:
            repo = Repository(name="TestRepo", path=str(tmp_path), language="python", file_count=2, status="ready")
            s.add(repo)
            s.flush()

            bug = BugReport(repository_id=repo.id, title="mul fails", description="returns sum instead of product")
            s.add(bug)
            s.flush()

            ep = DebuggingEpisode(bug_report_id=bug.id, status="needs_review")
            s.add(ep)
            s.flush()

            patch = PatchProposal(
                episode_id=ep.id,
                file_path="calc.py",
                original_code="def mul(a, b):\n    return a + b\n",
                patched_code="def mul(a, b):\n    return a * b\n",
                explanation="Fix mul operator"
            )
            s.add(patch)
            s.commit()
            ep_id = ep.id

        with client.session_transaction() as sess:
            sess['user_id'] = 1
            sess['is_admin'] = True

        resp = client.post(f'/api/patch/apply/{ep_id}')
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['success'] is True
        assert data['test_status'] == 'passed'

        with open_user_session(1, STRATEGIES, PROMPTS, user_db_dir=user_db_dir) as s:
            refreshed_ep = s.get(DebuggingEpisode, ep_id)
            assert refreshed_ep.status == 'success'
            assert refreshed_ep.patch_applied is True
            assert refreshed_ep.patch_success is True
            refreshed_patch = s.query(PatchProposal).filter_by(episode_id=ep_id).first()
            assert refreshed_patch.test_passed_after is True

        rev_resp = client.post(f'/api/patch/revert/{ep_id}')
        assert rev_resp.status_code == 200
        rev_data = rev_resp.get_json()
        assert rev_data['success'] is True

        with open_user_session(1, STRATEGIES, PROMPTS, user_db_dir=user_db_dir) as s:
            refreshed_ep = s.get(DebuggingEpisode, ep_id)
            assert refreshed_ep.patch_applied is False
    finally:
        app.config.pop('USER_DB_DIR', None)
        dispose_all_user_engines()

