"""Shared corpus topic labels and search constraints."""
TOPICS = {
    "ai_ml": ("AI và học máy", "Mạng RNN là gì?"),
    "math_stats": ("Toán và thống kê", "Hồi quy tuyến tính dựa trên những giả định nào?"),
    "nlp_llm": ("Xử lý ngôn ngữ và mô hình ngôn ngữ", "BERT biểu diễn ngữ cảnh như thế nào?"),
    "computer_vision": ("Thị giác máy tính", "CNN là gì?"),
    "systems_algorithms": ("Hệ thống và thuật toán", "Các tác giả đo thời gian chạy thuật toán như thế nào?"),
    "information_retrieval": ("Tìm kiếm thông tin", "BM25 xếp hạng tài liệu dựa vào đâu?"),
}

TOPIC_PAPERS = "SELECT paper_id FROM papers WHERE json_extract(metadata_json, '$.corpus_primary_topic') = ?"


def matching_chunks(db, query, limit, topic=None):
    condition = "" if topic is None else f"AND c.paper_id IN ({TOPIC_PAPERS})"
    params = (query, limit) if topic is None else (query, topic, limit)
    return db.execute(
        "SELECT c.metadata_json FROM search CROSS JOIN chunks c ON c.embedding_row=search.rowid-1 "
        f"WHERE search MATCH ? {condition} ORDER BY bm25(search) LIMIT ?", params
    ).fetchall()
