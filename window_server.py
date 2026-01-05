"""Simple web server that exposes a PDF analysis workflow.

Users can upload a PDF that contains English sentences. The server analyses each
sentence with the provided spaCy/Gemini helpers, rebuilds a LaTeX document, and
compiles a brand-new PDF. The UI consists of three pages:

1. Upload page with drag-and-drop.
2. Loading/progress page that shows analysed sentences vs. total sentences.
3. Result page where the processed PDF can be downloaded.

Run the server on Windows and expose it via http://<ip>:8585.
"""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import fitz
from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from google import genai
from werkzeug.utils import secure_filename

import editpdf
from geminiapi import analyze_sentence_with_gemini, translate_sentence_with_gemini
from latex_pdf_creator import (
    init_latexbuilder,
    input_detail_sentence,
    input_standard_sentence,
    make_new_tex,
)
from spacy_analyzer import (
    analysis_sentence_ingredients,
    merge_punct,
    merge_with_relative_clauses,
    translate_to_ingredient_of_korean,
)


load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s in %(module)s: %(message)s",
)


ALLOWED_EXTENSIONS = {"pdf"}
BASE_TEX_PATH = Path(os.getenv("BASE_TEX_PATH", "example.tex")).resolve()
UPLOAD_ROOT = Path(os.getenv("UPLOAD_DIR", "uploads")).resolve()
OUTPUT_ROOT = Path(os.getenv("GENERATED_DIR", "generated_pdfs")).resolve()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SERVER_PORT = int(os.getenv("SERVER_PORT", "9214"))

UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 50 MB


@dataclass
class JobState:
    job_id: str
    filename: str
    upload_path: Path
    status: str = "queued"
    message: Optional[str] = None
    total_sentences: int = 0
    processed_sentences: int = 0
    success_sentences: int = 0
    failed_sentences: int = 0
    pdf_path: Optional[Path] = None
    tex_path: Optional[Path] = None
    created_at: float = field(default_factory=time.time)
    page_count: int = 0
    start_page: int = 1
    end_page: int = 1


jobs: Dict[str, JobState] = {}
jobs_lock = threading.Lock()


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_job(job_id: str) -> Optional[JobState]:
    with jobs_lock:
        return jobs.get(job_id)


def update_job(job_id: str, **updates) -> None:
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return
        for key, value in updates.items():
            setattr(job, key, value)


def collect_sentences(pdf_path: Path, start_page: int = 1, end_page: Optional[int] = None) -> List[Tuple[int, str]]:
    """Return (page_no, sentence) pairs for the selected page range."""

    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    start = max(1, start_page)
    end = min(end_page or total_pages, total_pages)

    pairs: List[Tuple[int, str]] = []
    for page_number in range(start, end + 1):
        page = doc[page_number - 1]
        sentences = editpdf.extract_sentences_from_page(page)
        for sentence in sentences:
            clean = sentence.strip()
            if clean:
                pairs.append((page_number, clean))
    doc.close()
    return pairs


def process_job(job_id: str) -> None:
    job = get_job(job_id)
    if not job:
        return

    logging.info("[%s] Starting PDF processing for %s", job_id, job.filename)

    if not BASE_TEX_PATH.exists():
        update_job(job_id, status="failed", message=f"기본 LaTeX 템플릿을 찾을 수 없습니다: {BASE_TEX_PATH}")
        return

    if not GEMINI_API_KEY:
        update_job(job_id, status="failed", message="환경 변수 GEMINI_API_KEY를 설정해주세요.")
        return

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        config = genai.types.GenerateContentConfig(temperature=0.0)
    except Exception as exc:
        update_job(job_id, status="failed", message=f"Gemini 클라이언트 초기화 실패: {exc}")
        return

    try:
        sentence_pairs = collect_sentences(job.upload_path, job.start_page, job.end_page)
    except Exception as exc:
        logging.exception("[%s] Failed to extract sentences", job_id)
        update_job(job_id, status="failed", message=f"PDF에서 문장을 추출하지 못했습니다: {exc}")
        return

    total = len(sentence_pairs)
    processed = 0
    success_count = 0
    failed_count = 0
    update_job(
        job_id,
        status="processing",
        total_sentences=total,
        processed_sentences=0,
        success_sentences=0,
        failed_sentences=0,
    )

    builder = init_latexbuilder()

    for idx, (_, sentence) in enumerate(sentence_pairs, start=1):
        sentence_success = True
        try:
            ingredient_sentence = analysis_sentence_ingredients(sentence)
            ingredient_sentence = merge_punct(ingredient_sentence)
            ingredient_sentence = merge_with_relative_clauses(ingredient_sentence)
        except Exception as exc:
            logging.warning("[%s] Sentence analysis failed: %s", job_id, exc)
            ingredient_sentence = []

        translate_result = None
        if ingredient_sentence:
            for attempt in range(3):
                translate_result = analyze_sentence_with_gemini(ingredient_sentence, client, config)
                if translate_result:
                    break
                time.sleep(3)

        if not translate_result:
            fallback_translation = translate_sentence_with_gemini(sentence, client, config) or sentence
            input_standard_sentence(builder, fallback_translation)
            input_standard_sentence(builder, sentence)
            sentence_success = False
        else:
            translate_to_ingredient_of_korean(ingredient_sentence)
            final_sentence = translate_result[-1].get("sentence_all") if translate_result else None
            if not final_sentence:
                final_sentence = translate_sentence_with_gemini(sentence, client, config) or sentence
            input_standard_sentence(builder, final_sentence)

            trans_idx = 0
            ingre_idx = 0

            while trans_idx < len(translate_result) - 1 and ingre_idx < len(ingredient_sentence):
                trans_key = list(translate_result[trans_idx].keys())[0]
                trans_value = list(translate_result[trans_idx].values())[0]
                ingre_key = list(ingredient_sentence[ingre_idx].keys())[0]
                ingre_value = list(ingredient_sentence[ingre_idx].values())[0]

                if trans_key == ingre_key:
                    input_detail_sentence(builder, trans_key, trans_value, ingre_value)
                else:
                    trans_concat_key = trans_key
                    trans_concat_value = trans_value
                    ingre_concat_key = ingre_key
                    ingre_concat_value = ingre_value

                    while True:
                        clean_trans = trans_concat_key.replace(" ", "").replace("'", "").replace('"', "")
                        clean_ingre = ingre_concat_key.replace(" ", "").replace("'", "").replace('"', "")

                        if clean_trans == clean_ingre:
                            input_detail_sentence(builder, trans_concat_key, trans_concat_value, ingre_concat_value)
                            break

                        if len(clean_trans) > len(clean_ingre):
                            if ingre_idx >= len(ingredient_sentence) - 1:
                                input_detail_sentence(builder, trans_concat_key, trans_concat_value, ingre_concat_value)
                                break
                            ingre_idx += 1
                            next_ingre_key = list(ingredient_sentence[ingre_idx].keys())[0]
                            next_ingre_value = list(ingredient_sentence[ingre_idx].values())[0]
                            ingre_concat_key += " " + next_ingre_key
                            ingre_concat_value += " " + next_ingre_value
                        else:
                            if trans_idx >= len(translate_result) - 2:
                                input_detail_sentence(builder, trans_concat_key, trans_concat_value, ingre_concat_value)
                                break
                            trans_idx += 1
                            next_trans_key = list(translate_result[trans_idx].keys())[0]
                            next_trans_value = list(translate_result[trans_idx].values())[0]
                            trans_concat_key += " " + next_trans_key
                            trans_concat_value += " " + next_trans_value

                trans_idx += 1
                ingre_idx += 1

        processed += 1
        if sentence_success:
            success_count += 1
        else:
            failed_count += 1

        update_job(
            job_id,
            processed_sentences=processed,
            success_sentences=success_count,
            failed_sentences=failed_count,
        )

    try:
        output_tex = OUTPUT_ROOT / f"{job_id}.tex"
        tex_path, pdf_path = make_new_tex(
            builder,
            base_tex_path=str(BASE_TEX_PATH),
            out_tex_path=str(output_tex),
            compile_pdf_flag=True,
        )
    except Exception as exc:
        logging.exception("[%s] Failed to compile LaTeX", job_id)
        update_job(job_id, status="failed", message=f"LaTeX PDF 생성 실패: {exc}")
        return

    if not pdf_path:
        update_job(job_id, status="failed", message="LaTeX 컴파일은 성공했지만 PDF 파일을 찾을 수 없습니다.")
        return

    update_job(job_id, status="completed", tex_path=Path(tex_path), pdf_path=Path(pdf_path))
    logging.info("[%s] Job completed. PDF created at %s", job_id, pdf_path)


@app.route("/", methods=["GET"])
def index():
    return render_template("upload.html")


@app.route("/upload", methods=["POST"])
def upload_pdf():
    if "pdf" not in request.files:
        abort(400, description="PDF 파일을 선택해주세요.")

    file = request.files["pdf"]
    if file.filename == "":
        abort(400, description="파일 이름을 확인해주세요.")

    if not allowed_file(file.filename):
        abort(400, description="PDF 파일만 업로드할 수 있습니다.")

    filename = secure_filename(file.filename)
    job_id = uuid.uuid4().hex
    job_dir = UPLOAD_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    saved_path = job_dir / filename
    file.save(saved_path)

    try:
        doc = fitz.open(saved_path)
        page_count = len(doc)
        doc.close()
    except Exception as exc:
        logging.exception("[%s] Failed to open uploaded PDF", job_id)
        abort(400, description=f"PDF 페이지 수를 확인하지 못했습니다: {exc}")

    initial_status = "queued" if page_count <= 1 else "awaiting_range"
    state = JobState(
        job_id=job_id,
        filename=filename,
        upload_path=saved_path,
        status=initial_status,
        page_count=page_count,
        start_page=1,
        end_page=page_count,
    )
    with jobs_lock:
        jobs[job_id] = state

    if page_count <= 1:
        worker = threading.Thread(target=process_job, args=(job_id,), daemon=True)
        worker.start()
        return redirect(url_for("loading", job_id=job_id))

    return redirect(url_for("select_range", job_id=job_id))


@app.route("/range/<job_id>", methods=["GET", "POST"])
def select_range(job_id: str):
    job = get_job(job_id)
    if not job:
        abort(404)

    if job.page_count <= 1:
        return redirect(url_for("loading", job_id=job_id))

    if request.method == "POST":
        try:
            start_page = int(request.form.get("start_page", 1))
            end_page = int(request.form.get("end_page", job.page_count))
        except ValueError:
            abort(400, description="페이지 번호는 숫자여야 합니다.")

        if not 1 <= start_page <= job.page_count or not 1 <= end_page <= job.page_count or start_page > end_page:
            abort(400, description="페이지 범위를 다시 확인해주세요.")

        update_job(job_id, start_page=start_page, end_page=end_page, status="queued")
        worker = threading.Thread(target=process_job, args=(job_id,), daemon=True)
        worker.start()
        return redirect(url_for("loading", job_id=job_id))

    return render_template("select_range.html", job=job)


@app.route("/loading/<job_id>")
def loading(job_id: str):
    job = get_job(job_id)
    if not job:
        abort(404)
    if job.status == "awaiting_range" and job.page_count > 1:
        return redirect(url_for("select_range", job_id=job_id))
    return render_template("loading.html", job_id=job_id)


@app.route("/status/<job_id>")
def job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        abort(404)

    return jsonify(
        {
            "status": job.status,
            "message": job.message,
            "total_sentences": job.total_sentences,
            "processed_sentences": job.processed_sentences,
            "success_sentences": job.success_sentences,
            "failed_sentences": job.failed_sentences,
            "filename": job.filename,
        }
    )


@app.route("/result/<job_id>")
def result(job_id: str):
    job = get_job(job_id)
    if not job:
        abort(404)
    return render_template("result.html", job=job)


@app.route("/download/<job_id>")
def download(job_id: str):
    job = get_job(job_id)
    if not job or job.status != "completed" or not job.pdf_path:
        abort(404)
    return send_file(
        job.pdf_path,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"processed_{job.filename}",
    )


def run_server():
    app.run(host="0.0.0.0", port=SERVER_PORT, debug=False)


if __name__ == "__main__":
    run_server()
