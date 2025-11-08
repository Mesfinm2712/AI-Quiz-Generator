import fitz  # PyMuPDF
import sys
import os
from flask import Flask, render_template, request
from dotenv import load_dotenv
from openai import OpenAI
import json
import re
import random

load_dotenv()  # Load environment variables from .env
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = "uploads"
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# The API Key is hidden as an environment variable for security concerns.
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def generate_mcq(text_chunk, num_questions=3):
    prompt = f"""
    Generate {num_questions} multiple-choice questions based on this text.
    Make sure the questions test conceptual understanding rather than memorization.
    Include one correct answer and three plausible distractors.
    Return ONLY valid JSON (no markdown, no commentary) in this structure:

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

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7
    )

    content = response.choices[0].message.content.strip()

    # Remove ```json wrappers if present
    content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.MULTILINE).strip()

    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        print("⚠️ JSON parse error:", e)
        print("Raw model output:\n", content)
        return []

# Break down the text into chunks. This is easier for the AI model to understand and parse the information
def chunk_text(text, chunk_size=2000):
    words = text.split()
    chunks = []
    for i in range(0, len(words), chunk_size):
        chunks.append(" ".join(words[i:i+chunk_size]))
    return chunks

# Open pdf to extract the text from it
def extract_text_from_pdf(pdf_path):
    doc = fitz.open(pdf_path)
    text = ""
    for page in doc:
        text += page.get_text()
    return text


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        if "pdf_file" not in request.files:
            return "No file uploaded", 400
        file = request.files["pdf_file"]
        if file.filename == "":
            return "No selected file", 400
        file_path = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
        file.save(file_path)
        # 🧠 Get number of questions from the form. Defaults to 5.
        try:
            num_questions = int(request.form.get("num_questions", 5))
        except ValueError:
            num_questions = 5
        text = extract_text_from_pdf(file_path)
        chunks = chunk_text(text)
        # Distribute questions roughly evenly across chunks
        quiz_data = []
        questions_per_chunk = max(1, num_questions // len(chunks))
        for chunk in chunks:
            mcqs = generate_mcq(chunk, questions_per_chunk)
            quiz_data.extend(mcqs)
            if len(quiz_data) >= num_questions:
                break
        # Trim to exact requested number
        quiz_data = quiz_data[:num_questions]
        # Randomize the questions so that they are not in order
        random.shuffle(quiz_data)
        # Render the quiz
        return render_template("results.html", quiz_data=quiz_data)
    # Render the homepage. This is where the user can select a pdf that has all the source material they would like to use for studying.
    return render_template("index.html")

# To run this locally, please do the following:
# vim .env > OPENAI_API_KEY=sk-proj-xxxxxxxxxxxxxxxxxxxxxxxxxxxx (where xxxx represents your API key)
# python3 -m pip install python-dotenv
# python3 app.py (this runs the program locally)
if __name__ == "__main__":
    app.run(debug=True)
