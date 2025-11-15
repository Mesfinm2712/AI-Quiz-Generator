import os
from dotenv import load_dotenv
import fitz
import json
import re
import random
from flask import Blueprint, request, render_template, session, redirect, url_for
from openai import OpenAI


load_dotenv() 

quiz_bp = Blueprint('quiz', __name__)
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def extract_text_from_pdf(pdf_path):
    doc = fitz.open(pdf_path)
    return "".join(page.get_text() for page in doc)

def chunk_text(text, chunk_size=1000):
    words = text.split()
    return [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]

def generate_mcq(text_chunk, num_questions=3):
    prompt = f"""
    Generate {num_questions} multiple-choice questions based on this text.
    Focus on conceptual understanding rather than memorization.
    Each question should include one correct answer, three plausible distractors,
    and a short explanation.

    Return ONLY valid JSON in this structure:
    [
      {{
        "question": "...",
        "options": ["...", "...", "...", "..."],
        "correct_answer": "...",
        "explanation": "..."
      }}
    ]

    Text: {text_chunk}
    """
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )
        content = response.choices[0].message.content.strip()
        content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.MULTILINE).strip()
        return json.loads(content)
    except Exception:
        return []

@quiz_bp.route('/', methods=['GET', 'POST'])
def index():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    if request.method == "POST":
        file = request.files.get("pdf_file")
        if not file or file.filename == "":
            return "No file uploaded", 400

        from werkzeug.utils import secure_filename
        filename = secure_filename(file.filename)
        file_path = os.path.join(UPLOAD_FOLDER, filename)
        file.save(file_path)

        try:
            num_questions = int(request.form.get("num_questions", 5))
        except ValueError:
            num_questions = 5
        if num_questions > 50:
            return "Please select 50 or fewer questions.", 400

        text = extract_text_from_pdf(file_path)
        chunks = chunk_text(text)
        os.remove(file_path)  # delete after processing

        min_per_chunk = 5
        max_possible = len(chunks) * min_per_chunk
        message = None
        if max_possible < num_questions:
            message = f"PDF too short. Only {max_possible} questions generated."
            num_questions = max_possible

        quiz_data = []
        remaining = num_questions
        for chunk in chunks:
            if remaining <= 0:
                break
            batch_size = min(5, remaining)
            mcqs = generate_mcq(chunk, batch_size)
            quiz_data.extend(mcqs)
            remaining -= len(mcqs)

        quiz_data = quiz_data[:num_questions]
        random.shuffle(quiz_data)
        if not quiz_data:
            message = "No questions could be generated. Try a different PDF."

        return render_template("results.html", quiz_data=quiz_data, message=message)

    return render_template("index.html")
