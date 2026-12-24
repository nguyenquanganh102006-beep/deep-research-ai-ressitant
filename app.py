"""Streamlit interface for one-paper local PDF question answering."""

from __future__ import annotations

from typing import Any
from collections import Counter

import os
from pathlib import Path
import sqlite3
import re
import time

import streamlit as st

# Set the UI profile before config reads evidence switches. CLI runs stay independent.
for feature in (
    "LOOP_TRACE", "SIGNATURE_LABELS", "SCOPE_AUDIT", "TABLE_VISION",
    "SUPPLEMENT", "TABLE_LAYOUT_EVIDENCE", "PROCEDURE_EVIDENCE", "FORMULA_EVIDENCE",
    "EXACT_CALCULATION", "PROSE_EVIDENCE", "ALGORITHM_BOX", "TABLE_BLOCKS",
):
    os.environ["DEEPRESEARCH_" + feature] = "1"
os.environ["DEEPRESEARCH_PROCEDURE_SEARCH"] = "0"
os.environ["DEEPRESEARCH_MATH_REVIEW"] = "0"

from config import (
    FORMULA_EVIDENCE, MAX_PAGES, MAX_UPLOAD_BYTES, MODEL_NAME, MODEL_PRESETS, NUM_CTX, PAPERS_DIR,
    PROCEDURE_EVIDENCE, TABLE_LAYOUT_EVIDENCE,
)
from src.library import (
    CATALOG_DB, CORPUS_INDEX, available_papers, download_arxiv_pdf, number_corpus_sources, search_catalog, valid_citation_numbers,
)
from src.storage import append_jsonl, list_documents, paper_dir, read_json


_DIRECT_ANSWER_LABELS = {
    "softmax": "Tính softmax từ logit đề bài",
    "ece": "Tính ECE từ số mẫu, độ chính xác và độ tin cậy",
    "reliability_position": "Đối chiếu vị trí với đường chéo hiệu chuẩn",
    "figure_step_ratio": "Chia hai số bước đã đối chiếu trong hình",
    "mce": "Lấy độ lệch hiệu chuẩn lớn nhất",
    "temperature_confidence": "Tính độ tin cậy sau hiệu chỉnh nhiệt độ",
    "one_vs_all_probabilities": "Chuẩn hóa xác suất theo tổng điểm từng lớp",
    "summed_nll": "Tính tổng NLL từ xác suất của lớp đúng",
    "sigmoid_derivative": "Tính đạo hàm sigmoid tại giá trị được hỏi",
    "batch_statistics": "Tính trung bình, phương sai và giá trị chuẩn hóa của lô",
    "convolutional_batch_counts": "Tính số giá trị kích hoạt và cặp tham số theo bản đồ đặc trưng",
    "leaky_attention_score": "Tính điểm attention qua LeakyReLU",
    "attention_head_dimensions": "Tính kích thước đầu ra khi gộp các head",
    "attention_complexity": "Thế kích thước đồ thị vào cận độ phức tạp",
    "table_rate_comparison": "Đối chiếu hai tỷ lệ và tính chênh lệch từ bảng",
    "table_metric_change": "Tính chênh lệch từ hàng và cột được hỏi",
    "relative_calibration_drop": "Tính mức giảm ECE tuyệt đối và tương đối từ bảng",
    "dataset_description": "Đối chiếu mô tả dữ liệu trong PDF",
    "study_protocol": "Đối chiếu bảng khảo sát với phương pháp thu thập",
    "reporting_detail": "Đối chiếu chi tiết được hỏi với phạm vi của nguồn PDF",
    "scaling_parameter_count": "Đếm hệ số từ định nghĩa hiệu chuẩn",
    "theorem_bound": "Đọc số lượng từ phát biểu định lý",
    "line_search_setting": "Đối chiếu thiết lập line search từ PDF",
    "prompt_evidence": "Đối chiếu prompt với nội dung in trong PDF",
    "procedure_operations": "Đọc các dòng mã giả theo thứ tự trong nguồn",
}


st.set_page_config(page_title="DeepResearch Lite", page_icon="📄", layout="wide", initial_sidebar_state="auto")
st.html(Path(__file__).with_name("interface.css"))
st.html("""<div class="dr-brand"><span>◈</span> DeepResearch <small>Lite</small></div>""")


@st.cache_data(ttl=30, show_spinner=False)
def _ollama_status(model_name: str) -> tuple[bool, str]:
    from src.llm import check_ollama
    return check_ollama(model_name)


_panel_number = 0


def _panel(label):
    # Historic turns may cite the same page multiple times.
    global _panel_number
    _panel_number += 1
    return st.expander(label, key=f"evidence-{st.session_state.navigation}-{_panel_number}-{label}", on_change="rerun")


@st.cache_data(max_entries=12, show_spinner=False)
def _page_image(path, page, bbox, stamp):
    from src.parser import render_page_png
    return render_page_png(path, page, bbox=bbox)


def show_page(path, page, *, bbox=None, caption=None):
    """Keep the conversation usable when an archived PDF is no longer readable."""
    try:
        image = _page_image(path, page, bbox, file_stamp(path))
    except (OSError, ValueError, RuntimeError):
        st.caption(f"Không mở được trang {page}. Hãy kiểm tra tệp PDF gốc.")
        return
    st.image(image, caption=caption or f"Trang {page}", width="stretch")


def _render_sources(sources: list[dict[str, Any]], show_scores: bool = False) -> None:
    panel = _panel(f"Đoạn văn đã tra cứu ({len(sources)})")
    if panel.open:
        with panel:
            for item in sources:
                page_start = item.get("page_start", "?")
                page_end = item.get("page_end", page_start)
                page_label = str(page_start) if page_start == page_end else f"{page_start}–{page_end}"
                st.markdown(
                    f"**[Trang {page_label}]** · `{item.get('type', 'text')}` · "
                    f"{item.get('section') or 'không có tiêu đề'} · `{item.get('chunk_id', '')}`"
                )
                if show_scores:
                    st.caption(
                        f"dense={item.get('dense_score', 0):.3f} · "
                        f"BM25={item.get('bm25_score', 0):.3f} · "
                        f"RRF={item.get('rrf_score', 0):.4f}"
                    )
                st.markdown(str(item.get("content", "")), unsafe_allow_html=False)
                representations = item.get("representations") or {}
                latex_candidate = representations.get("latex_candidate")
                if latex_candidate:
                    status = representations.get("latex_status")
                    label = (
                        "LaTeX suy ra tự động · chưa xác minh"
                        if status == "heuristic_unverified"
                        else "LaTeX chuẩn hóa từ phần trích xuất"
                    )
                    st.caption(label + " · chỉ để hỗ trợ tìm kiếm; hãy đối chiếu PDF gốc")
                    st.code(str(latex_candidate), language="latex")
                code_text = representations.get("code_text")
                if code_text:
                    code_kind = representations.get("code_kind") or "verbatim_extraction"
                    st.caption(
                        "Mã giả trích xuất nguyên văn"
                        if code_kind == "pseudocode"
                        else "Code trích xuất nguyên văn"
                    )
                    st.code(str(code_text), language="text")
                for warning in item.get("parse_warning", []):
                    st.caption(warning)
                st.divider()


def _render_focused_source(pdf_path, result):
    groups = {}
    for key, label in (("table_evidence", "Bảng nguồn"), ("procedure_evidence", "Mã giả nguồn"),
                       ("formula_evidence", "Công thức nguồn"), ("scan_evidence", "Vùng chữ OCR")):
        if evidence := result.get(key):
            label = evidence.get("label", label)
            for region in evidence.get("regions") or [evidence]:
                page = region["page"]
                kind = region.get("label", label)
                display = {"passage": "Văn bản gốc", "table": "Bảng gốc", "formula": "Công thức",
                           "procedure": "Thuật toán", "code": "Mã nguồn"}.get(kind, kind)
                boxes = groups.setdefault((display, page), [])
                if region.get("bbox") not in boxes:
                    boxes.append(region.get("bbox"))
    for (display, page), boxes in groups.items():
        panel = _panel(f"{display} · Trang {page}")
        if panel.open:
            with panel:
                for bbox in boxes:
                    show_page(pdf_path, page, bbox=bbox)


def _render_cited_pages(pdf_path, result):
    for page in valid_citation_numbers(result):
        panel = _panel(f"Trích dẫn · Trang {page}")
        if panel.open:
            with panel:
                show_page(pdf_path, page, caption=f"Trang {page} · PDF gốc")


HOME, PDF, LIBRARY = "Trang chủ", "Hỏi PDF", "Kho tài liệu"
from src.structured import enabled as structured_enabled
RESEARCH = "Nghiên cứu"


def navigate(destination):
    st.session_state.navigation = destination


def file_stamp(path):
    stat = path.stat()
    return stat.st_mtime_ns, stat.st_size, stat.st_ino


@st.cache_data(show_spinner=False, max_entries=8)
def _paper_count(path, stamp):
    return f"{int(read_json(path)['papers']):,}".replace(",", ".")


def snapshot_size(path):
    try:
        return _paper_count(path, file_stamp(path))
    except (OSError, KeyError, ValueError, TypeError):
        return "—"


from datetime import date, timedelta
from uuid import uuid4
from src import conversations
from src.update_rules import focus_update_rules
from src.adaptive_qa import LABELS, expand_request, gather
from src.answer_synthesis import synthesize
from src.intent_router import route
from src.chat_questions import question_error, resolve_followup, followup_context, names_only, omit_inline_assignments
from src.topic_scope import TOPICS
from src.library import corpus_record


def select_thread(scope, thread):
    st.session_state["thread:" + scope] = thread
    kind, identifier = scope.split(":", 1)
    if kind == "research":
        if not structured_enabled():
            st.session_state.history_notice = "Hãy bật tìm kiếm có cấu trúc để mở hội thoại này."
            return
        st.session_state.research_scope = scope
        st.session_state.research_view = "Hỏi đáp"
        navigate(RESEARCH)
        return
    if kind == "pdf":
        if identifier and not (paper_dir(identifier) / "metadata.json").is_file():
            st.session_state.history_notice = "PDF của cuộc trò chuyện này không còn trong thư viện."
            return
        st.session_state.active_document_id = identifier
        st.session_state.pop("document_choice", None)
        st.session_state.pop("pdf_hits", None)
        st.session_state.opening_pdf_thread = True
        navigate(PDF)
    else:
        paper = None if identifier == "all" else identifier
        if paper and not paper.startswith("topic:"):
            try:
                record = corpus_record(paper)
                if not record or paper not in available_papers([record]):
                    raise ValueError("Missing source")
            except (OSError, ValueError, sqlite3.Error):
                st.session_state.history_notice = "Không mở được bài gốc. Hãy kiểm tra lại kho tài liệu."
                return
            st.session_state.catalog_results = [record]
        st.session_state.selected_paper = paper
        st.session_state.pop("library_scope", None)
        navigate(LIBRARY)


def start_new():
    st.session_state.thread_filter = ""
    if st.session_state.navigation == PDF:
        scope = "pdf:" + (st.session_state.get("active_document_id") or "")
    elif st.session_state.navigation == LIBRARY:
        scope = "library:" + (st.session_state.get("selected_paper") or "all")
    elif st.session_state.navigation == RESEARCH:
        from src.structured.ui import scope_of
        scope = st.session_state.get("research_scope", scope_of())
    else:
        scope = "library:all"
    select_thread(scope, uuid4().hex)


@st.fragment(run_every=2)
def watch_answers(scope, thread, pending_ids):
    if conversations.waiting_turns(scope, thread) != pending_ids:
        st.rerun()


def open_thread(scope):
    key = "thread:" + scope
    if key not in st.session_state:
        st.session_state[key] = next((tid for src, tid, _, _ in recent if src == scope), uuid4().hex)
    active = st.session_state[key]
    pending_ids = conversations.waiting_turns(scope, active)
    if pending_ids:
        watch_answers(scope, active, pending_ids)
    return active, conversations.history(scope, active), bool(pending_ids)


@st.dialog("Xóa cuộc trò chuyện?")
def confirm_delete(source, tid, title, created):
    st.text(title)
    st.caption(f"{created} · Toàn bộ câu hỏi và trả lời trong cuộc trò chuyện này sẽ bị xóa vĩnh viễn. PDF vẫn được giữ lại.")
    cancel, remove = st.columns(2)
    if cancel.button("Hủy", width="stretch"):
        st.rerun()
    if remove.button("Xóa cuộc trò chuyện", type="primary", key="confirm_delete", width="stretch"):
        try:
            removed = conversations.delete_thread(source, tid)
        except sqlite3.Error:
            st.error("Chưa xóa được cuộc trò chuyện. Hãy thử lại.")
            return
        key = "thread:" + source
        if st.session_state.get(key) == tid:
            st.session_state[key] = uuid4().hex
        st.session_state.deleted_notice = "Đã xóa cuộc trò chuyện." if removed else "Cuộc trò chuyện đã được xóa trước đó."
        st.rerun()


delete_target = None
recent = conversations.recent()
if notice := st.session_state.pop("deleted_notice", None):
    st.toast(notice)
if notice := st.session_state.pop("history_notice", None):
    st.info(notice)
with st.sidebar:
    st.markdown("### DeepResearch")
    st.button("Trò chuyện mới", icon=":material/edit_square:", key="new_chat",
              width="stretch", on_click=start_new)
    with st.container(key="thread_history"):
        query = st.text_input("Tìm cuộc trò chuyện", placeholder="Tìm cuộc trò chuyện", key="thread_filter",
                              icon=":material/search:", label_visibility="collapsed")
        group = None
        today = date.today()
        current = st.session_state.get("navigation")
        selected_doc = st.session_state.get("document_choice", st.session_state.get("active_document_id"))
        selected_source = st.session_state.get("library_scope", st.session_state.get("selected_paper"))
        scope = ("pdf:" + (selected_doc or "") if current == PDF
                 else "library:" + (selected_source or "all") if current == LIBRARY else "")
        if current == RESEARCH:
            scope = st.session_state.get("research_scope", "")
        active = st.session_state.get("thread:" + scope,
            next((tid for source, tid, _, _ in recent if source == scope), None))
        duplicates = Counter(" ".join(title.split())[:80] for _, _, title, _ in recent)
        visible = conversations.recent(query.strip()) if query.strip() else recent
        for source, tid, title, created in visible:
            day = date.fromisoformat(created[:10])
            label = "Hôm nay" if day == today else "Hôm qua" if day == today - timedelta(days=1) else "Trước đó"
            if label != group:
                st.html(f'<div class="history-date">{label}</div>')
                group = label
            selected = source == scope and tid == active
            icon = "description" if source.startswith("pdf:") else "library_books"
            caption = " ".join(title.split())[:80]
            if duplicates[caption] > 1:
                caption = f"{created[11:16]} · {caption}"
            open_chat, remove_chat = st.columns([5, 1], gap=None, vertical_alignment="center")
            open_chat.button(caption, key="history_" + tid,
                      icon=f":material/{icon}:", width="stretch", help=f"{created} · {title}",
                      type="primary" if selected else "secondary",
                      on_click=select_thread, args=(source, tid))
            if remove_chat.button("", icon=":material/delete_outline:", key="delete_chat_" + tid,
                                  help="Xóa cuộc trò chuyện", width="stretch"):
                delete_target = (source, tid, title, created)
        if group is None:
            st.caption("Không tìm thấy cuộc trò chuyện." if query else "Cuộc trò chuyện sẽ hiện ở đây.")
    with st.expander("Cài đặt mô hình", icon=":material/tune:"):
        model_name = st.selectbox("Model Ollama", tuple(dict.fromkeys((MODEL_NAME, *MODEL_PRESETS))))
        st.caption(f"Ngữ cảnh · {NUM_CTX} token")
        if st.button("Kiểm tra kết nối Ollama"):
            reachable, status = _ollama_status(model_name)
            (st.success if reachable else st.warning)(status)


if delete_target:
    confirm_delete(*delete_target)


def show_topic_scope():
    try:
        counts = read_json(CORPUS_INDEX / "quality_report.json")["topic_counts"]
    except (OSError, ValueError, KeyError):
        counts = {}
    if counts:
        size = f"{sum(counts.values()):,}".replace(",", ".")
        with st.expander(f"Phạm vi kho · {size} bài thuộc {len(counts)} nhóm nghiên cứu"):
            st.table([
                {"Chủ đề": title, "Số bài": counts.get(key, 0), "Câu hỏi gợi ý": question}
                for key, (title, question) in TOPICS.items()
            ])
            st.write("Hỏi toàn kho để tìm khái niệm, phương pháp và ứng dụng. "
                     "Chọn một bài để hỏi sâu về số liệu, bảng, công thức hoặc mã giả.")
            st.caption("Chỉ các PDF đã lập chỉ mục được dùng làm nguồn. Kết quả tìm kiếm có thể bỏ sót đoạn liên quan.")


home, pdf, library, catalog_tab, corpus_tab, *research_tabs = st.tabs(
    [HOME, PDF, LIBRARY, "Catalog B", "Corpus C"] + ([RESEARCH] if structured_enabled() else []),
    key="navigation", on_change="rerun"
)
entering_pdf = pdf.open and st.session_state.get("last_tab") != PDF
st.session_state.last_tab = st.session_state.navigation
opening_thread = st.session_state.pop("opening_pdf_thread", False)
if research_tabs and research_tabs[0].open:
    from src.structured.ui import workspace
    with research_tabs[0]:
        workspace(open_thread, model_name)
    st.stop()
if home.open:
    st.html(f"""
    <section class="dr-hero">
        <div class="dr-kicker">THƯ VIỆN NGHIÊN CỨU</div>
        <h1>Hỏi đáp tài liệu khoa học</h1>
        <p>Đặt câu hỏi bằng tiếng Việt hoặc tiếng Anh và mở trang PDF được trích dẫn để kiểm tra câu trả lời.</p>
        <div class="dr-stats">
            <div><b>{snapshot_size(CATALOG_DB.with_name("manifest.json"))}</b> bài trong danh mục arXiv</div>
            <div><b>{snapshot_size(CORPUS_INDEX / "manifest.json")}</b> bài có thể hỏi đáp</div>
        </div>
    </section>
    """)
    left, right = st.columns(2)
    with left.container(border=True, key="personal"):
        st.markdown(":material/description:")
        st.subheader("PDF của bạn")
        st.write("Tải lên một PDF hoặc mở lại tài liệu đã lưu trên máy.")
        st.caption("Thử hỏi · Phương pháp này có những hạn chế gì?")
        st.button("Mở PDF của tôi", icon=":material/arrow_forward:", icon_position="right", on_click=navigate, args=(PDF,), width="stretch")
    with right.container(border=True, key="shared"):
        st.markdown(":material/library_books:")
        st.subheader("Kho tài liệu chung")
        st.write("Hỏi trên nhiều bài nghiên cứu hoặc tìm một bài để đọc kỹ.")
        st.caption("Thử hỏi · Các nghiên cứu đánh giá độ chính xác bằng cách nào?")
        st.button("Khám phá kho tài liệu", icon=":material/arrow_forward:", icon_position="right", on_click=navigate, args=(LIBRARY,), type="primary", width="stretch")
    with st.container(border=True, key="question_guide"):
        st.subheader("Phạm vi hỏi đáp")
        st.write("Kho chung bao gồm AI và học máy, toán và thống kê, xử lý ngôn ngữ, "
                 "thị giác máy tính, hệ thống và thuật toán, cùng tìm kiếm thông tin.")
        st.markdown("**Bạn có thể hỏi gì?**")
        st.markdown(
            "- **Toàn kho** · Tìm hiểu khái niệm hoặc so sánh phương pháp. "
            "“CNN và RNN khác nhau thế nào khi xử lý dữ liệu?”\n"
            "- **Một bài trong kho** · Tìm tên bài, chọn bài trong *Phạm vi trả lời* rồi hỏi sâu. "
            "“Trong bảng 2, mô hình nào đạt F1 cao nhất và cao hơn mô hình cơ sở bao nhiêu?”\n"
            "- **PDF của bạn** · Chỉ dùng nội dung tệp đang mở. "
            "“Giải thích từng bước của thuật toán và ý nghĩa các biến trong công thức.”"
        )
        show_topic_scope()
        st.caption(":material/info: Chỉ các PDF đã lập chỉ mục mới được dùng để trả lời. "
                   "Bài chỉ có thông tin thư mục có thể tìm theo tên. Nếu có PDF, bạn có thể tải lên để hỏi riêng.")
    st.stop()

from src.llm import LocalInferenceError, answer_question, check_ollama, needs_visual_evidence

def show_prompt(prompt):
    with st.chat_message("user"):
        st.write(prompt)


def warm_search():
    from src.corpus.index import model_info
    model_info()


@st.cache_resource(show_spinner=False)
def prepare_search():
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=1)
    task = pool.submit(warm_search)
    pool.shutdown(wait=False)
    return task


def open_indexed_article(paper):
    st.session_state.pop("pdf_hits", None)
    st.session_state.catalog_results = [paper]
    st.session_state.selected_paper = paper["paper_id"]
    st.session_state.pop("library_scope", None)
    navigate(LIBRARY)


def prepare_catalog_import(paper):
    st.session_state.pdf_hits = [paper]
    st.session_state.pop("pdf_hit", None)
    navigate(PDF)


def show_browser(corpus):
    from src.library import browse_papers, publication_years

    prefix = "corpus_view" if corpus else "catalog_view"
    root = CORPUS_INDEX if corpus else CATALOG_DB.parent
    total = snapshot_size(root / "manifest.json")
    st.header("Thư viện PDF" if corpus else "Danh mục nghiên cứu")
    st.caption(f"{total} PDF đã lập chỉ mục · Chọn một bài để hỏi hoặc tải bản gốc." if corpus else
               f"{total} bài báo arXiv · Xem tóm tắt trước khi chọn bài để hỏi.")
    topics = ({key: label for key, (label, _) in TOPICS.items()} if corpus else
              {"computer_science": "Khoa học máy tính", "mathematics": "Toán học", "statistics": "Thống kê"})
    pg = prefix + "_page"

    def reset_page():
        st.session_state[pg] = 0

    with st.container(border=True):
        query = st.text_input("Tìm bài báo", placeholder="Tên bài, từ khóa, mã arXiv hoặc DOI",
                              key=prefix+"_query", on_change=reset_page)
        a, b = st.columns([2, 1])
        topic = a.selectbox("Chủ đề", ["", *topics], format_func=lambda t: topics.get(t, "Tất cả chủ đề"),
                            key=prefix+"_topic", on_change=reset_page)
        year = b.selectbox("Năm xuất bản", [None, *publication_years(corpus)],
                           format_func=lambda y: str(y) if y else "Tất cả các năm",
                           key=prefix+"_year", on_change=reset_page)
    page = st.session_state.get(pg, 0)
    size = 6
    count, papers = browse_papers(corpus, query, topic, year, page, size)
    if not count:
        st.info("Không có bài phù hợp. Thử bỏ bộ lọc hoặc tìm bằng từ khóa tiếng Anh.")
        return
    try:
        local = available_papers(papers)
    except (sqlite3.Error, OSError, ValueError):
        local = {}
        st.warning("Không đọc được chỉ mục PDF. Bạn vẫn có thể xem thông tin bài báo.")
    pages = (count + size - 1) // size
    left, prev, nxt = st.columns([3, 1, 1], vertical_alignment="center")
    left.caption(f"{count:,} kết quả · Trang {page+1}/{pages}".replace(",", "."))
    for col, step, label in [(prev, -1, "Trước"), (nxt, 1, "Sau")]:
        col.button(label, key=prefix+label, disabled=not 0 <= page+step < pages,
                   on_click=st.session_state.update, args=({pg: page+step},), width="stretch")
    for paper in papers:
        key = paper["paper_id"]
        uid = prefix + key
        with st.container(border=True):
            st.markdown("**" + paper["title"] + "**")
            authors = paper.get("author_names") or []
            st.caption(" · ".join(filter(None, [str(paper.get("publication_year") or ""), key,
                       ", ".join(authors[:3]) + ("…" if len(authors) > 3 else "")])))
            with st.expander("Tóm tắt"):
                st.text(paper.get("abstract") or "Chưa có tóm tắt.")
            action, source = st.columns(2)
            if key in local:
                action.button("Hỏi bài này", key=uid, type="primary", width="stretch",
                              on_click=open_indexed_article, args=(paper,))
            else:
                action.button("Mở trong Hỏi PDF", key=uid, width="stretch",
                              on_click=prepare_catalog_import, args=(paper,))
            if corpus and key in local:
                source.download_button("Tải PDF", local[key][1].read_bytes, mime="application/pdf",
                                       file_name=key.replace(":", "-")+".pdf", key=uid+"file",
                                       on_click="ignore", width="stretch")
            else:
                source.link_button("Xem trên arXiv", "https://arxiv.org/abs/"+key.removeprefix("arxiv:"), width="stretch")


if catalog_tab.open or corpus_tab.open:
    try:
        show_browser(corpus_tab.open)
    except (OSError, sqlite3.Error, ValueError):
        st.warning("Không mở được dữ liệu của thư viện này. Bạn vẫn có thể dùng tab Hỏi PDF.")
    st.stop()


if library.open:
    preparation = prepare_search()


    st.html('<div class="dr-kicker">THƯ VIỆN CHUNG</div>')
    st.header("Hỏi trong kho tài liệu")
    st.write("Hỏi toàn kho, chọn một chủ đề hoặc tìm một bài báo để hỏi riêng.")
    show_topic_scope()
    with st.form("catalog_search"):
        field, submit = st.columns([4, 1], vertical_alignment="bottom")
        catalog_query = field.text_input("Tìm bài trong danh mục", placeholder="Tiêu đề, chủ đề, mã arXiv hoặc DOI")
        submitted = submit.form_submit_button("Tìm bài", width="stretch")
    if submitted and not any(c.isalnum() for c in catalog_query):
        st.info("Nhập tiêu đề, chủ đề, mã arXiv hoặc DOI để tìm bài.")
        submitted = False
    if submitted:
        st.session_state.catalog_results = []
        if not (st.session_state.get("library_scope") or "").startswith("topic:"):
            st.session_state.selected_paper = None
        try:
            st.session_state.catalog_results = search_catalog(catalog_query)
            if not st.session_state.catalog_results:
                st.info("Không tìm thấy bài phù hợp. Hãy thử từ khóa khác.")
        except (OSError, ValueError, sqlite3.Error):
            st.warning("Không mở được danh mục. Bạn vẫn có thể hỏi trên toàn kho hoặc tải PDF riêng.")
    results = st.session_state.get("catalog_results", [])
    local_papers = {}
    if results:
        try:
            local_papers = available_papers(results)
        except (OSError, ValueError, sqlite3.Error):
            st.warning("Không đọc được chỉ mục PDF của kho.")
        details = st.expander(f"{len(results)} kết quả · {len(local_papers)} bài có thể hỏi đáp", on_change="rerun")
        if details.open:
            with details:
                for paper in results:
                    key = paper["paper_id"]
                    st.write(paper["title"])
                    availability = "Có thể hỏi đáp" if key in local_papers else "Chỉ có thông tin thư mục"
                    st.caption(f"{key} · {paper.get('publication_year') or '?'} · {availability}")
                    st.caption(", ".join(paper.get("author_names") or []))
        if not local_papers:
            st.info("Các kết quả này chưa có PDF trong kho. Bạn có thể tải bản PDF của mình ở tab Hỏi PDF.")
    topic_labels = {"topic:" + key: title for key, (title, _) in TOPICS.items()}
    options = ["", *topic_labels, *local_papers]
    previous = st.session_state.get("selected_paper")
    if submitted or "library_scope" not in st.session_state:
        st.session_state.library_scope = previous if previous in options else ""
    selection = st.selectbox(
        "Phạm vi trả lời", options, key="library_scope",
        format_func=lambda key: topic_labels[key] if key in topic_labels else
            (local_papers[key][0] if key else "Toàn bộ kho tài liệu"),
    )
    st.session_state.selected_paper = selection or None
    topic = selection.split(":", 1)[1] if selection in topic_labels else None
    paper_id = selection if selection in local_papers else None
    scope_label = topic_labels.get(selection, "Toàn kho")
    if paper_id:
        st.download_button("Tải PDF đã chọn", local_papers[paper_id][1].read_bytes, on_click="ignore",
                           file_name=paper_id.replace(":", "-") + ".pdf", mime="application/pdf")
    if paper_id:
        pipeline = "v7"
    else:
        pipeline = "multi"
        if topic:
            st.caption(f"Chỉ dùng nguồn thuộc nhóm {scope_label}.")
    scope = "library:" + (selection or "all")
    thread, past, waiting = open_thread(scope)
    engine = f"{model_name} · " + ("Một bài" if paper_id else scope_label)
    for prompt, previous_engine, saved in past:
        show_prompt(prompt)
        with st.chat_message("assistant"):
            if not saved or saved.get("error"):
                st.caption(saved["error"] if saved else ("… Đang trả lời" if waiting else "Chưa có câu trả lời cho lượt này."))
                continue
            result = saved["result"]
            sources = {int(k): v for k, v in saved["sources"].items()}
            matches = saved["matches"]
            retrieval_seconds = saved["retrieval"]
            elapsed = saved["elapsed"]
            answer_model = previous_engine.removesuffix(" · V7")
            if result.get("answer_method") in LABELS:
                answer_model += " · " + LABELS[result["answer_method"]]
            answer = result["answer"]
            if paper_id is None:
                answer = re.sub(r"\[(?:Trang|Page)\s+(\d+)\]", lambda m: f"[Nguồn {m[1]}]", answer, flags=re.I)
            st.markdown(answer)
            st.caption(f"Tổng {elapsed:.2f}s · Chờ khởi tạo tìm kiếm {saved['init']:.2f}s")
            if label := _DIRECT_ANSWER_LABELS.get(result.get("calculation") or result.get("answer_method")):
                st.caption(f"{answer_model} · {label} | Tìm nguồn: {retrieval_seconds:.2f}s")
            else:
                st.caption(f"{answer_model} | Tìm nguồn: {retrieval_seconds:.2f}s | Ollama: {result['latency_seconds']:.2f}s")
            if result["citation_warning"]:
                if paper_id is None and not result.get("citations"):
                    st.caption("Chưa có trích dẫn xác nhận. Hãy thử tên đầy đủ hoặc chọn một bài cụ thể.")
                else:
                    st.caption(result["citation_warning"])
            for number in valid_citation_numbers(result):
                entry = sources.get(number)
                if entry is None:
                    continue
                pages_label = str(entry["start"]) if entry["start"] == entry["end"] else f"{entry['start']}–{entry['end']}"
                label = f"{entry['title']} · Trang {pages_label}"
                if paper_id is None:
                    label = f"Nguồn {number} | {label}"
                panel = _panel(label)
                if panel.open:
                    with panel:
                        for page in range(entry["start"], entry["end"] + 1):
                            show_page(Path(entry["pdf"]), page)
            if paper_id is not None:
                _render_focused_source(local_papers[paper_id][1], result)
                _render_sources(matches)
    question_key = thread
    question = st.chat_input("Hỏi về bài đã chọn…" if paper_id else f"Hỏi về {scope_label}…" if topic else "Đặt câu hỏi cho toàn kho…", key=f"corpus-question-{question_key}")
    if question and question.strip():
        if problem := question_error(question):
            st.info(problem)
            st.stop()
        request_started = time.perf_counter()
        show_prompt(question)
        original = question
        question = expand_request(resolve_followup(original, past), past)
        subject, prior = followup_context(original, question, past)
        pending = st.chat_message("assistant").empty()
        pending.markdown(f"**…** Đang phân tích câu hỏi · {engine}")
        # Streamlit may stop a superseded script at a UI call. Persist before the next one.
        turn = conversations.begin(scope, thread, original, engine)
        try:
            ready, detail = check_ollama(model_name)
            if not ready:
                raise RuntimeError(detail)
            mode, hints = route(question, model_name)
            pending.markdown(f"**…** {LABELS.get(mode, 'Đang trả lời')} · Đang tìm nguồn · {engine}")
            started = time.perf_counter()
            try:
                preparation.result()
            except Exception:
                prepare_search.clear()
                raise
            init_seconds = time.perf_counter() - started
            started = time.perf_counter()
            from src.corpus.index import search as search_corpus
            from src.parser import render_evidence_pages
            matches = gather(question, mode, lambda q: search_corpus(CORPUS_INDEX, q, paper_id=paper_id, topic=topic),
                             multi=paper_id is None, hints=hints, topic=topic)
            if prior and not paper_id and not hints:
                seen = {item["chunk_id"] for item in prior}
                related = [item for item in matches if item["chunk_id"] not in seen
                           and any(item["paper_id"] == earlier["paper_id"] for earlier in prior)]
                matches = (prior + related)[:5]
            retrieval_seconds = time.perf_counter() - started
            if not matches:
                raise ValueError("Không tìm thấy đoạn nguồn.")
            if paper_id is None:
                numbered, sources = number_corpus_sources(matches)
                if not numbered:
                    raise ValueError("Không có PDF cho các đoạn nguồn tìm được.")
                guidance = ""
                if prior:
                    guidance = (
                        "Câu hỏi tiếp nối định nghĩa vừa trích dẫn ở nguồn đầu. Nếu nguồn đó đủ, "
                        "chỉ trả lời từ nguồn đó. Đừng thêm cấu hình của thí nghiệm khác. "
                        "Khi chỉ hỏi tên, chỉ nêu tên, không thêm công thức hoặc ký hiệu toán học. "
                        "Không khái quát thông số của một thí nghiệm thành thuộc tính chung."
                    )
                if re.search(r"\b(?:công thức|phương trình|formula|equation)\b", question, re.I):
                    numbered = focus_update_rules(question, numbered)
                    guidance += (
                        " Viết rõ công thức được hỏi bằng LaTeX, gồm các phương trình cập nhật liên quan "
                        "và giải thích ký hiệu. Nếu nguồn là mã giả, chuyển từng phép gán toán học thành "
                        "phương trình. Giữ nguyên biến thể và sao chép chính xác cả tử và mẫu của số mũ phân số trong nguồn. Chỉ nêu tham số hoặc số thuật toán "
                        "là chưa đủ. Nêu rõ phần nào không đọc được, không tự điền ký hiệu."
                    )
                if names_only(question) and prior:
                    numbered = [dict(item, content=omit_inline_assignments(item["content"])) for item in numbered]
                    guidance += " Chỉ liệt kê các tên được hỏi cùng nguồn. Bỏ qua mọi phương trình."
                if mode:
                    for n, chunk in enumerate(numbered, 1):
                        chunk["paper_title"] = sources[n]["title"]
                    result = synthesize(question, mode, numbered, model_name, hints=hints, multi=True)
                else:
                    result = answer_question(question, numbered, model_name=model_name,
                                             citation_unit="source", extra_system_prompt=guidance)
            else:
                source = local_papers[paper_id][1]
                if mode and any(x.get("content", "").strip() for x in matches):
                    result = synthesize(question, mode, matches, model_name, hints=hints, pdf=source)
                else:
                    images = render_evidence_pages(source, matches, question=question) if needs_visual_evidence(question, matches) else None
                    result = answer_question(
                        question, matches, images, model_name=model_name,
                        table_pdf_path=source if TABLE_LAYOUT_EVIDENCE else None,
                        procedure_pdf_path=source if PROCEDURE_EVIDENCE else None,
                        formula_pdf_path=source if FORMULA_EVIDENCE else None,
                        calculation_pdf_path=source, qa_profile=pipeline,
                    )
                sources = {page: dict(pdf=source, start=page, end=page, paper_id=paper_id,
                                     title=local_papers[paper_id][0])
                           for page in result["evidence_pages"]}
            definitions = []
            if paper_id is None:
                cited = set(valid_citation_numbers(result))
                definitions = [chunk for chunk in matches if chunk.get("focused_prose")
                               and any(n in cited and entry["paper_id"] == chunk["paper_id"]
                                       and entry["start"] == chunk["page_start"] for n, entry in sources.items())]
            conversations.finish(turn, dict(result=result, sources=sources, matches=matches if paper_id else [],
                                             subject=subject, cited_definitions=definitions[:2],
                                             retrieval=retrieval_seconds, init=init_seconds,
                                             elapsed=time.perf_counter() - request_started))
        except Exception as exc:
            conversations.finish(turn, {"error": f"Không thể trả lời từ kho tài liệu: {exc}"})
        st.rerun()
    st.stop()

from src.ingest import IngestionError, ingest_pdf_bytes, index_artifacts_valid
from src.metrics import capture_resource_metrics
from src.parser import render_evidence_pages
from src.retriever import retrieve
PAPERS_DIR.mkdir(parents=True, exist_ok=True)
st.html('<div class="dr-kicker">TÀI LIỆU CÁ NHÂN</div>')
st.header("Hỏi trên một PDF")
st.caption(f"Tìm bài trong danh mục hoặc dùng PDF của bạn. Giới hạn khi nhập PDF mới là {MAX_UPLOAD_BYTES // (1024 * 1024)} MB và {MAX_PAGES} trang.")
@st.cache_data(ttl=15, max_entries=4, show_spinner=False)
def saved_documents(root):
    from src.document_titles import document_title, filename_label
    documents = list_documents()
    for item in documents:
        item["display_title"] = document_title(paper_dir(item["document_id"]), item)
    documents.sort(key=lambda item: not item["display_title"])
    for item in documents:
        if not item["display_title"]:
            item["display_title"] = filename_label(item)
    return documents


@st.cache_data(max_entries=64, show_spinner=False)
def valid_index(directory, metadata, stamps):
    return index_artifacts_valid(directory, metadata)


def current_index_valid(directory, metadata):
    try:
        stamps = tuple(file_stamp(directory / name) for name in ("chunks.json", "pages.json", "embeddings.npy"))
    except OSError:
        return False
    return valid_index(directory, metadata, stamps)


def pdf_catalog_picker():
    with st.form("pdf_catalog_form"):
        left, right = st.columns([4, 1], vertical_alignment="bottom")
        query = left.text_input(
            f"Tìm trong {snapshot_size(CATALOG_DB.with_name('manifest.json'))} bài báo arXiv",
            placeholder="Tên bài báo, từ khóa, mã arXiv hoặc DOI",
        )
        submitted = right.form_submit_button("Tìm bài", width="stretch")
    if submitted:
        st.session_state.pdf_hits = []
        if not any(c.isalnum() for c in query):
            st.info("Nhập tên bài, từ khóa hoặc mã bài báo.")
        else:
            try:
                st.session_state.pdf_hits = search_catalog(query)
                st.session_state.pop("pdf_hit", None)
                if not st.session_state.pdf_hits:
                    st.info("Không tìm thấy bài phù hợp. Thử từ khóa tiếng Anh hoặc mã arXiv.")
            except (OSError, ValueError, sqlite3.Error):
                st.warning("Chưa mở được danh mục. Bạn vẫn có thể tải PDF từ máy.")
    hits = st.session_state.get("pdf_hits", [])
    if not hits:
        return
    by_id = {item["paper_id"]: item for item in hits}
    key = st.selectbox("Chọn bài báo", list(by_id), key="pdf_hit",
                       format_func=lambda k: by_id[k]["title"])
    paper = by_id[key]
    authors = paper.get("author_names") or []
    st.caption(" · ".join(filter(None, [str(paper.get("publication_year") or ""), key,
                                       ", ".join(authors[:3]) + ("…" if len(authors)>3 else "")])))
    with st.expander("Tóm tắt bài báo"):
        st.text(paper.get("abstract") or "Chưa có tóm tắt.")
    try:
        indexed = key in available_papers([paper])
    except (OSError, ValueError, sqlite3.Error):
        indexed = False
    action, link = st.columns([2, 1])
    link.link_button("Xem trên arXiv", "https://arxiv.org/abs/" + key.removeprefix("arxiv:"), width="stretch")
    if indexed:
        action.button("Hỏi riêng bài này trong kho", on_click=open_indexed_article,
                      args=(paper,), type="primary", width="stretch")
    elif action.button("Tải PDF và hỏi", type="primary", width="stretch"):
        try:
            with st.spinner("Đang tải PDF từ arXiv…"):
                data = download_arxiv_pdf(key, MAX_UPLOAD_BYTES)
        except ValueError as exc:
            st.warning(str(exc))
            st.stop()
        return data, key.removeprefix("arxiv:").replace("/", "-") + ".pdf"


documents = saved_documents(PAPERS_DIR)
incoming = None
if st.session_state.get("pdf_ingestion") is None:
    incoming = pdf_catalog_picker()
    if st.session_state.get("pdf_hits") and not incoming:
        if st.button("Đóng kết quả và quay lại PDF đã lưu"):
            st.session_state.pop("pdf_hits", None)
            st.rerun()
        st.stop()
    st.caption("Hoặc tải PDF từ máy")
documents = saved_documents(PAPERS_DIR)
with st.container(key="pdf_drop"):
    uploaded = st.file_uploader(
        "Kéo thả PDF vào khung hoặc bấm Upload để chọn tệp", key=f"upload-{st.session_state.get('upload_serial', 0)}",
        type=["pdf"],
        accept_multiple_files=False,
        max_upload_size=max(1, MAX_UPLOAD_BYTES // (1024 * 1024)),
        help="PDF được lưu cục bộ dưới data/papers/.",
    )
if incoming or uploaded is not None or st.session_state.get("pdf_ingestion") is not None:
    job = st.session_state.get("pdf_ingestion")
    if incoming or st.button("Xử lý tài liệu", type="primary", disabled=uploaded is None or job is not None):
        from concurrent.futures import ThreadPoolExecutor
        pool = ThreadPoolExecutor(max_workers=1)
        job = pool.submit(ingest_pdf_bytes, *(incoming or (uploaded.getvalue(), uploaded.name)))
        pool.shutdown(wait=False)
        st.session_state.pdf_ingestion = job
    if job is not None:
        try:
            with st.spinner("Đang kiểm tra, trích xuất từng trang và lập chỉ mục trên CPU…"):
                metadata, reused = job.result()
            st.session_state.active_document_id = metadata["document_id"]
            st.session_state.upload_notice = (
                "Đã mở lại PDF từ chỉ mục đã lưu." if reused
                else f"Đã xử lý {metadata['page_count']} trang. Bạn có thể đặt câu hỏi."
            )
            st.session_state.upload_serial = st.session_state.get("upload_serial", 0) + 1
            st.session_state.pop("pdf_hits", None)
            saved_documents.clear()
            st.session_state.document_choice = metadata["document_id"]
            st.session_state.pop("pdf_ingestion", None)
            st.rerun()
        except IngestionError as exc:
            st.session_state.pop("pdf_ingestion", None)
            st.error(
                f"Không thể hoàn tất parse/index: {exc}. "
                "File gốc đã được lưu cục bộ để có thể thử lại sau khi sửa môi trường."
            )
        except Exception as exc:
            st.session_state.pop("pdf_ingestion", None)
            st.error(f"Không xử lý được file: {exc}")
    if uploaded is not None:
        st.caption("Xử lý tệp này hoặc bỏ tệp đã chọn để tiếp tục hỏi trên PDF đã lưu.")
        st.stop()

if upload_notice := st.session_state.pop("upload_notice", None):
    st.toast(upload_notice, icon=":material/check_circle:")

document_by_id = {item["document_id"]: item for item in documents}
document_ids = list(document_by_id)
previous_id = st.session_state.get("active_document_id")
if previous_id not in document_ids:
    previous_id = next(
        (
            item["document_id"]
            for item in documents
            if item.get("parse_status") in {"ok", "warning"}
        ),
        "",
    )

title_counts = Counter(item["display_title"] for item in documents)


def document_label(value):
    if not value:
        return "Chọn bài báo"
    item = document_by_id[value]
    title = item["display_title"]
    if title_counts[title] > 1:
        variants = [doc for doc in document_ids if document_by_id[doc]["display_title"] == title]
        return f"{title} · Bản {variants.index(value) + 1} ({item['filename']})"
    return title


if st.session_state.get("document_choice") not in ["", *document_ids]:
    st.session_state.document_choice = previous_id or ""
selected_id = st.selectbox(
    "Bài báo đã lưu", options=[""] + document_ids, key="document_choice",
    format_func=document_label, placeholder="Tìm theo tên bài báo",
)
if selected_id != st.session_state.get("active_document_id"):
    st.session_state.active_document_id = selected_id

if not selected_id:
    st.info("Tìm bài báo hoặc tải lên PDF để bắt đầu. Tài liệu đã lập chỉ mục sẽ xuất hiện ở đây sau khi mở lại app.")
    st.stop()

metadata = document_by_id[selected_id]
directory = paper_dir(selected_id)
if metadata.get("parse_status") == "error":
    st.error(metadata.get("parse_error", "Tài liệu chưa được lập chỉ mục hoàn tất."))
    st.stop()

if metadata.get("parse_status") not in {"ok", "warning"}:
    st.warning("Tài liệu chưa hoàn tất lập chỉ mục. Hãy xử lý lại PDF để tiếp tục.")
    st.stop()
if (not current_index_valid(directory, metadata)
        or not (directory / "source.pdf").is_file()
        or not (directory / "parsed.md").is_file()):
    st.error("Index thiếu hoặc hỏng. Hãy tải lại cùng PDF để lập chỉ mục lại.")
    st.stop()

parse_warnings = metadata.get("parse_warnings", [])
notes = {}
for warning in parse_warnings:
    notes.setdefault(warning["message"], set()).add(warning["page_number"])
preview, details = st.columns([1, 1.4], vertical_alignment="center")
show_preview = preview.toggle("Xem trang gốc", key=f"show-{selected_id}")
if notes:
    pages_to_check = set().union(*notes.values())
    with details.popover(f"{len(pages_to_check)} trang cần đối chiếu", icon=":material/info:", type="tertiary"):
        for message, numbers in notes.items():
            st.markdown("**Trang " + ", ".join(map(str, sorted(numbers))) + "**")
            st.caption(message)
if show_preview:
    pages = read_json(directory / "pages.json")
    page_numbers = [int(page["page_number"]) for page in pages]
    preview_page_number = st.selectbox(
        "Trang xem trước", options=page_numbers, key=f"preview-{selected_id}"
    )
    preview_page = next(page for page in pages if page["page_number"] == preview_page_number)
    if preview_page.get("parser_warning"):
        for warning in preview_page["parser_warning"]:
            st.caption(warning)
    markdown_col, original_col = st.columns(2)
    with markdown_col:
        st.markdown("**Markdown đã trích xuất**")
        st.markdown(
            preview_page.get("markdown") or "*(Không trích xuất được nội dung văn bản.)*",
            unsafe_allow_html=False,
        )
    with original_col:
        st.markdown("**Trang PDF gốc**")
        show_page(directory / "source.pdf", preview_page_number, caption=f"PDF gốc · trang {preview_page_number}")


pipeline = "v7"
scope = "pdf:" + selected_id
thread, past, waiting = open_thread(scope)
engine = model_name
for prompt, previous_engine, message in past:
    show_prompt(prompt)
    if not message:
        st.caption("… Đang trả lời" if waiting else "Chưa có câu trả lời cho lượt này.")
        continue
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message["role"] == "assistant":
            if message.get("citation_warning"):
                st.caption(message["citation_warning"])
            if message.get("model_name"):
                st.caption(previous_engine.removesuffix(" · V7") + message.get("timing", ""))
            if message.get("sources"):
                _render_focused_source(directory / "source.pdf", message)
                _render_cited_pages(directory / "source.pdf", message)
                _render_sources(message["sources"])

question = st.chat_input("Hỏi về PDF đang chọn…", key=f"pdf-question-{thread}")
if entering_pdf and not opening_thread:
    # Chat messages auto-scroll to the last answer. Keep the uploader in view on tab entry.
    st.html("""<script>
        setTimeout(() => {
            const drop = document.querySelector(".st-key-pdf_drop");
            if (drop && drop.getBoundingClientRect().top < 0) {
                drop.scrollIntoView({block: "center", behavior: "instant"});
            }
        }, 500);
    </script>""", unsafe_allow_javascript=True)
if question and question.strip():
    if problem := question_error(question):
        st.info(problem)
        st.stop()
    request_started = time.perf_counter()
    show_prompt(question)
    original = question
    question = expand_request(resolve_followup(original, past), past)
    with st.chat_message("assistant"):
        pending = st.empty()
        pending.markdown(f"**…** Đang phân tích câu hỏi · {engine}")
        turn = conversations.begin(scope, thread, original, engine)
        stage = "retrieval"
        resources_before = None
        render_seconds = None
        try:
            ready, model_status = check_ollama(model_name)
            if not ready:
                raise LocalInferenceError("ollama", model_status)
            mode, hints = route(question, model_name)
            pending.markdown(f"**…** {LABELS.get(mode, 'Đang trả lời')} · Đang tìm nguồn · {engine}")
            started = time.perf_counter()
            matches = gather(question, mode, lambda q: retrieve(selected_id, q), hints=hints)
            retrieval_seconds = time.perf_counter() - started
            append_jsonl(
                directory / "retrieval_log.jsonl",
                {
                    "question": question,
                    "retrieval_seconds": round(retrieval_seconds, 3),
                    "retrieved_ids": [item["chunk_id"] for item in matches],
                    "dense_recovered_ids": [item["chunk_id"] for item in matches if item.get("dense_recall")],
                    "pages": sorted({item["page_start"] for item in matches}),
                    "scores": [
                        {
                            "chunk_id": item["chunk_id"],
                            "dense": item["dense_score"],
                            "bm25": item["bm25_score"],
                            "rrf": item["rrf_score"],
                        }
                        for item in matches
                    ],
                },
            )
            stage = "render"
            resources_before = capture_resource_metrics()
            render_started = time.perf_counter()
            if mode and any(x.get("content", "").strip() for x in matches):
                stage = "answer"
                result = synthesize(question, mode, matches, model_name, hints=hints, pdf=directory / "source.pdf")
            else:
                source_images = (
                    render_evidence_pages(
                        directory / "source.pdf", matches, question=question
                    )
                    if needs_visual_evidence(question, matches)
                    else None
                )
                render_seconds = round(time.perf_counter() - render_started, 3)
                stage = "answer"
                result = answer_question(
                    question, matches, source_images, model_name=model_name,
                    table_pdf_path=directory / "source.pdf" if TABLE_LAYOUT_EVIDENCE else None,
                    procedure_pdf_path=directory / "source.pdf" if PROCEDURE_EVIDENCE else None,
                    formula_pdf_path=directory / "source.pdf" if FORMULA_EVIDENCE else None,
                    calculation_pdf_path=directory / "source.pdf", qa_profile=pipeline,
                    scan_pdf_path=directory / "source.pdf" if any(item.get("ocr_regions") for item in matches) else None,
                    scan_table_pages=read_json(directory / "pages.json") if TABLE_LAYOUT_EVIDENCE else None,
                )
            resources_after = capture_resource_metrics()
            assistant_message = {
                "role": "assistant",
                "content": result["answer"],
                "timing": ((" · " + LABELS[mode] if mode else "") + f" · Tổng {time.perf_counter() - request_started:.2f}s"
                           f" · Tìm nguồn {retrieval_seconds:.2f}s"
                           f" · Ollama {result['latency_seconds']:.2f}s"),
                "model_name": result["model_name"],
                "sources": matches,
                "table_evidence": result.get("table_evidence"),
                "procedure_evidence": result.get("procedure_evidence"),
                "formula_evidence": result.get("formula_evidence"),
                "scan_evidence": result.get("scan_evidence"),
                "citations": result["citations"],
                "evidence_pages": result["evidence_pages"],
                "citation_warning": result["citation_warning"],
            }
            append_jsonl(
                directory / "qa_log.jsonl",
                {
                    "question": question,
                    "retrieval_seconds": round(retrieval_seconds, 3),
                    "retrieved_ids": [item["chunk_id"] for item in matches],
                    "answer": result["answer"],
                    "retrieved_pages": sorted({p for item in matches for p in range(item["page_start"], item["page_end"] + 1)}),
                    "visual_evidence_pages": result["visual_evidence_pages"],
                    "evidence_pages": result["evidence_pages"],
                    "evidence_chunks": result.get("evidence_chunks", []),
                    "table_evidence": result.get("table_evidence"),
                    "procedure_evidence": result.get("procedure_evidence"),
                    "formula_evidence": result.get("formula_evidence"),
                    "scan_evidence": result.get("scan_evidence"),
                    "scan_query_translation": result.get("scan_query_translation"),
                    "calculation": result.get("calculation"),
                    "answer_method": result.get("answer_method"),
                    "citation_valid_format": result["citation_valid_format"],
                    "citation_page_in_context": result["citation_page_in_context"],
                    "latency_seconds": result["latency_seconds"],
                    "render_seconds": render_seconds,
                    "citations": result["citations"],
                    "invalid_citations": result["invalid_citations"],
                    "model_name": result["model_name"],
                    "ollama_load_seconds": result["ollama_load_seconds"],
                    "output_truncated": result["output_truncated"],
                    "ollama_total_seconds": result["ollama_total_seconds"],
                    "prompt_eval_count": result["prompt_eval_count"],
                    "image_context_retry": result["image_context_retry"],
                    "eval_count": result["eval_count"],
                    "request_seconds": round(time.perf_counter() - request_started, 3),
                    "resources_before": resources_before,
                    "resources_after": resources_after,
                },
            )
        except Exception as exc:
            assistant_message = {
                "role": "assistant",
                "content": f"Yêu cầu chưa hoàn tất. {exc}" if isinstance(exc, LocalInferenceError)
                else "Yêu cầu chưa hoàn tất. Kiểm tra trạng thái Ollama/model và log ở terminal.",
                "sources": [],
                "citation_warning": "",
            }
            try:
                append_jsonl(
                    directory / "qa_log.jsonl",
                    {
                        "question": question,
                        "stage": stage,
                        "error_class": exc.kind if isinstance(exc, LocalInferenceError) else type(exc).__name__,
                        "error": str(exc),
                        "model_name": model_name,
                        "render_seconds": render_seconds,
                        "request_seconds": round(time.perf_counter() - request_started, 3),
                        "resources_before": resources_before,
                        "resources_at_failure": capture_resource_metrics(),
                    },
                )
            except OSError:
                pass
        conversations.finish(turn, assistant_message)
        pending.empty()
        st.rerun()
