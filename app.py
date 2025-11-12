import fitz  # PyMuPDF
import os
import re
import json
import random
from flask import Flask, render_template, request
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv() # Load environment variables from .env
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = "uploads"
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def extract_text_from_pdf(pdf_path):
    """Extract text from all pages of the PDF."""
    doc = fitz.open(pdf_path)
    text = ""
    for page in doc:
        text += page.get_text()
    return text


def chunk_text(text, chunk_size=1000):
    """Split text into manageable chunks for the AI model."""
    words = text.split()
    chunks = []
    for i in range(0, len(words), chunk_size):
        chunks.append(" ".join(words[i:i + chunk_size]))
    return chunks


def generate_mcq(text_chunk, num_questions=3):
    """Generate multiple-choice questions from a text chunk."""
    prompt = f"""
    Generate {num_questions} multiple-choice questions based on this text.
    Focus on conceptual understanding rather than memorization.
    Each question should include one correct answer, three plausible distractors,
    and a short explanation.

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

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7
        )

        content = response.choices[0].message.content.strip()
        # Remove ```json wrappers if present
        content = re.sub(r"^```(?:json)?|```$", "", content.strip(), flags=re.MULTILINE).strip()
        return json.loads(content)
    except json.JSONDecodeError as e:
        print("⚠️ JSON parse error:", e)
        print("Raw model output:\n", content)
        return []
    except Exception as e:
        print("⚠️ API error:", e)
        return []


# -----------------------------
# Flask Routes
# -----------------------------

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

        # Get requested number of questions
        try:
            num_questions = int(request.form.get("num_questions", 5))
        except ValueError:
            num_questions = 5

        # Limit to 50 max
        if num_questions > 50:
            return "❌ Please select 50 or fewer questions.", 400

        text = extract_text_from_pdf(file_path)
        chunks = chunk_text(text, chunk_size=1000)

        # Determine how many questions can realistically be generated
        min_num_questions = 5
        max_num_questions = len(chunks) * min_num_questions

        message = None
        if max_num_questions < num_questions:
            message = (
                f"Note: The PDF did not have enough material to generate "
                f"{num_questions} questions. Only {max_num_questions} were created."
            )
            num_questions = max_num_questions

        quiz_data = []
        remaining = num_questions

        # Generate in small, safe batches
        for chunk in chunks:
            if remaining <= 0:
                break

            batch_size = min(5, remaining)
            mcqs = generate_mcq(chunk, batch_size)
            quiz_data.extend(mcqs)
            remaining -= len(mcqs)

        quiz_data = quiz_data[:num_questions]
        random.shuffle(quiz_data)

        if len(quiz_data) == 0:
            message = "⚠️ Sorry, no questions could be generated. Try a smaller number or a more detailed PDF."

        # Pass the message to the results template
        return render_template("results.html", quiz_data=quiz_data, message=message)

    return render_template("index.html")

if __name__ == "__main__":
    app.run(debug=True)
