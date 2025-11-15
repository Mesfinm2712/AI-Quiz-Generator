import io
import pytest
from app import app, db
from models import User

# To run this test please run command:
# python3 -m pytest -q
# -----------------------------
# Pytest fixture for Flask client
# -----------------------------
@pytest.fixture
def client():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    app.config['WTF_CSRF_ENABLED'] = False

    with app.test_client() as client:
        with app.app_context():
            db.create_all()
        yield client
        with app.app_context():
            db.drop_all()


# -----------------------------
# Test signup, login, logout
# -----------------------------
def test_signup_login_logout(client):
    # Sign up
    response = client.post('/signup', data={
        'email': 'test@example.com',
        'password': 'password123'
    }, follow_redirects=True)
    assert b'Account created! Please log in.' in response.data

    # Login
    response = client.post('/login', data={
        'email': 'test@example.com',
        'password': 'password123'
    }, follow_redirects=True)
    assert response.status_code == 200
    assert b'Quiz Generator' in response.data or b'index' in response.data

    # Logout
    response = client.get('/logout', follow_redirects=True)
    assert b'Login' in response.data


# -----------------------------
# Test that index is protected
# -----------------------------
def test_index_requires_login(client):
    response = client.get('/')
    # Should redirect to login
    assert response.status_code == 302
    assert '/login' in response.headers['Location']


# -----------------------------
# Test quiz generation (mock)
# -----------------------------
def test_quiz_generation(client, monkeypatch):
    # First, sign up and log in
    client.post('/signup', data={'email': 'user@test.com', 'password': 'password'})
    client.post('/login', data={'email': 'user@test.com', 'password': 'password'})

    # Mock extract_text_from_pdf to return dummy text
    from quiz import extract_text_from_pdf
    def mock_extract_text_from_pdf(file_path):
        return "This is a test PDF content for generating quiz questions."
    monkeypatch.setattr("quiz.extract_text_from_pdf", mock_extract_text_from_pdf)

    # Mock generate_mcq to return fixed questions
    from quiz import generate_mcq
    def mock_generate_mcq(text_chunk, num_questions=3):
        return [{
            "question": f"Mock Question {i+1}",
            "options": ["A", "B", "C", "D"],
            "correct_answer": "A",
            "explanation": "Mock explanation"
        } for i in range(num_questions)]
    monkeypatch.setattr("quiz.generate_mcq", mock_generate_mcq)

    # Use a dummy file (contents don’t matter because we mocked extraction)
    fake_pdf = io.BytesIO(b"dummy pdf content")
    fake_pdf.filename = "test.pdf"

    response = client.post('/', data={
        'pdf_file': (fake_pdf, 'test.pdf'),
        'num_questions': '2'
    }, content_type='multipart/form-data')

    assert response.status_code == 200
    assert b'Mock Question 1' in response.data
    assert b'Mock Question 2' in response.data
