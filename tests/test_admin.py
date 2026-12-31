from app import app
from models.database_models import db, User


def test_admin_permission_boundary():
    app.config.update(TESTING=True)
    client = app.test_client()

    anonymous = client.get('/admin/dashboard')
    assert anonymous.status_code == 302
    assert '/admin/login' in anonymous.headers['Location']

    with app.app_context():
        user = User.query.filter_by(username='operator-test').first()
        if not user:
            user = User(username='operator-test', email='operator-test@example.com', is_admin=False)
            user.set_password('operator-password')
            db.session.add(user)
            db.session.commit()
        user_id = user.id

    with client.session_transaction() as session:
        session['user_id'] = user_id
        session['username'] = 'operator-test'
        session['is_admin'] = False
    assert client.get('/admin/dashboard').status_code == 403

    with client.session_transaction() as session:
        session['user_id'] = 1
        session['username'] = 'admin'
        session['is_admin'] = True
    assert client.get('/admin/dashboard').status_code == 200
    assert client.get('/admin/test-execution').status_code == 200
