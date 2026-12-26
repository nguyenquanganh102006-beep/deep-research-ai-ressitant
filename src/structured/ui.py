"""Structured workspace inside the existing Streamlit application."""
import json
from uuid import UUID
import streamlit as st

from src import conversations
from . import api, graph, search


def scope_of(pid="", sid=""):
    if isinstance(pid, list):
        pid = sorted(set(pid))
        if len(pid) < 2 or sid:
            raise ValueError("Invalid group")
    return "research:" + json.dumps([pid, sid], ensure_ascii=False)


def navigate(view, pid="", sid=""):
    st.session_state.research_view = view
    st.session_state.research_scope = scope_of(pid, sid)


def paper_button(pid, key, title="Xem bài"):
    st.button(title, key=key, on_click=navigate, args=("Chi tiết", pid))


GROUP_LIMIT = 4


def toggle_paper(pid, title):
    group = st.session_state.setdefault("research_picks", {})
    if pid in group:
        del group[pid]
    elif len(group) < GROUP_LIMIT:
        group[pid] = title


def pick_button(pid, title, key):
    group = st.session_state.get("research_picks", {})
    selected = pid in group
    st.button("Bỏ chọn" if selected else "Thêm vào nhóm", key="pick-"+key,
              disabled=not selected and len(group) >= GROUP_LIMIT,
              on_click=toggle_paper, args=(pid, title))


def selection():
    group = st.session_state.get("research_picks", {})
    if not group:
        st.caption(f'Chọn “Thêm vào nhóm” ở 2–{GROUP_LIMIT} bài để tổng hợp hoặc so sánh.')
        return
    a,b = st.columns([3,2])
    with a.expander(f"Nhóm đã chọn · {len(group)}/{GROUP_LIMIT} bài"):
        for pid,title in group.items():
            st.button(title, icon=":material/remove_circle_outline:", key="drop-"+pid,
                      help="Bỏ bài khỏi nhóm", on_click=toggle_paper, args=(pid,title))
        st.button("Bỏ chọn tất cả", on_click=group.clear)
    b.button("Hỏi nhóm đã chọn", type="primary", disabled=len(group)<2,
             on_click=navigate, args=("Hỏi đáp",list(group)))


def detail(pid):
    item = api.paper(pid)
    st.subheader(item["title"])
    pick_button(pid,item["title"],"detail")
    st.caption(" · ".join([str(item["year"] or ""), *item["categories"]]))
    st.write(", ".join(map(str, item["authors"])))
    st.write(item["abstract"])
    if (item["source_url"] or "").startswith(("https://","http://")):
        st.link_button("Mở bài gốc", item["source_url"])
    left, right = st.columns(2)
    left.button("Hỏi về bài này", type="primary", on_click=navigate, args=("Hỏi đáp", pid))
    right.button("Khám phá liên kết", on_click=navigate, args=("Đồ thị", pid))
    toc = {s["section_id"]: s for s in item["sections"]}
    if toc:
        def label(s):
            title = toc[s]["heading_path"] or "Phần không có tiêu đề"
            page = toc[s]["page_start"]
            return f"{title} · Trang {page}" if page else title
        sid = st.selectbox("Mục lục", list(toc), format_func=label,key="toc"+pid)
        read_section(sid)
    st.caption("Trạng thái đồ thị · " + item["graph_status"])
    if st.checkbox("Xem bài liên quan và trích dẫn", key="related"+pid):
        for label, rows in [("Liên quan", api.related(pid)), ("Trích dẫn",api.citations(pid)),
                            ("Được trích dẫn bởi",api.citations(pid,"incoming"))]:
            st.markdown("**"+label+"**")
            if not rows:
                st.caption("Chưa có liên kết đã xác minh.")
            for i, row in enumerate(rows):
                paper_button(row["paper_id"], label+str(i), row["title"])


def read_section(sid):
    s = api.section(UUID(sid))
    if s["page_start"]:
        st.caption(f'Trang {s["page_start"]}–{s["page_end"] or s["page_start"]}')
    st.button("Hỏi riêng phần này",key="ask"+sid,on_click=navigate,args=("Hỏi đáp",s["paper_id"],sid))
    if s["content"]:
        with st.container(height=340):
            st.text(s["content"])
    else:
        st.caption("Mục này chỉ có tiêu đề. Chọn một mục con để đọc nội dung.")


def lookup(view):
    with st.form("query"+view):
        query = st.text_input("Từ khóa, tên bài hoặc cụm từ trong tài liệu", key="text"+view)
        a,b,c = st.columns(3)
        year1 = a.number_input("Từ năm",1000,9999,value=None)
        year2 = b.number_input("Đến năm",1000,9999,value=None)
        cats = c.text_input("Ngành arXiv",placeholder="cs.CV, cs.LG")
        filters = dict(year_from=year1,year_to=year2,categories=[x.strip() for x in cats.split(",") if x.strip()])
        level = "paper"
        if view == "Tìm bài":
            author = st.text_input("Tác giả")
            if author.strip():
                filters["authors"] = [author.strip()]
        else:
            a,b = st.columns(2)
            filters["section_types"] = a.multiselect("Loại mục", search.SECTION_TYPES)
            filters["content_types"] = b.multiselect("Loại nội dung", search.CONTENT_TYPES)
            pid = st.text_input("Giới hạn theo mã bài",placeholder="arxiv:…")
            if pid.strip():
                filters["paper_ids"] = [pid.strip()]
            level = "chunk" if st.radio("Kết quả",["Mục","Đoạn"],horizontal=True)=="Đoạn" else "section"
        submit = st.form_submit_button("Tìm kiếm",type="primary")
    key = "hits"+view
    if submit:
        st.session_state.pop(key,None)
        st.session_state.pop("read_hit",None)
        if not query.strip():
            st.info("Nhập từ khóa để tìm kiếm.")
            return
        with st.spinner("Đang tìm nguồn…"):
            st.session_state[key] = api.find(api.Search(query=query,filters=filters,level=level))
    result = st.session_state.get(key)
    if not result:
        return
    for warning in result["warnings"]:
        st.caption(warning)
    if not result["results"]:
        st.info("Chưa tìm thấy kết quả phù hợp. Hãy thử nới bộ lọc.")
    for i, hit in enumerate(result["results"]):
        pid = hit["paper_id"]
        with st.container(border=True):
            st.markdown("**"+hit["paper_title"]+"**")
            st.caption(" · ".join(str(x) for x in [pid,hit["year"],", ".join(hit["authors"][:4]),hit.get("heading_path"),
                       f'Trang {hit["page_start"]}' if hit.get("page_start") else None] if x))
            st.text(hit["preview"])
            if (hit.get("source_url") or "").startswith(("http://","https://")):
                st.link_button("Bản gốc",hit["source_url"])
            a,b,c = st.columns(3)
            with a:
                paper_button(pid,"detail"+str(i))
            b.button("Hỏi về bài này",key="askhit"+str(i),on_click=navigate,args=("Hỏi đáp",pid))
            with c:
                pick_button(pid,hit["paper_title"],"hit"+str(i))
            if hit.get("section_id"):
                sid = str(hit["section_id"])
                if st.button("Đọc toàn mục",key="read"+str(i)+sid):
                    st.session_state["read_hit"] = (view,i,sid)
                if st.session_state.get("read_hit") == (view,i,sid):
                    read_section(sid)


TOPICS = {"ai_ml":"AI và học máy","computer_vision":"Thị giác máy tính",
          "math_stats":"Toán và thống kê","nlp_llm":"Ngôn ngữ và mô hình ngôn ngữ",
          "systems_algorithms":"Hệ thống và thuật toán","information_retrieval":"Tìm kiếm thông tin"}


def graph_filters(prefix):
    a,b,c=st.columns(3)
    start=a.number_input("Từ năm",1000,9999,value=None,key=prefix+"from")
    end=b.number_input("Đến năm",1000,9999,value=None,key=prefix+"to")
    topic=c.selectbox("Chủ đề",list(TOPICS),index=None,format_func=TOPICS.get,
                      placeholder="Mọi chủ đề",key=prefix+"topic")
    return search.validate("graph",dict(year_from=start,year_to=end,primary_topic=topic))


def graph_search():
    st.caption("Thử hỏi “Bài nào sử dụng BERT?” hoặc “Bài nào được đánh giá trên KITTI?”")
    structured=st.checkbox("Chọn từng quan hệ và thực thể")
    conditions=[]
    terms=[]
    operator="AND"
    if structured:
        operator=st.radio("Kết hợp điều kiện",["AND","OR"],horizontal=True)
        count=st.number_input("Số điều kiện",1,5,2)
        for i in range(count):
            a,b,c=st.columns(3)
            pred=a.selectbox("Quan hệ",sorted(graph.RANGES),key=f"pred{i}")
            name=b.text_input("Tên hoặc bí danh",key=f"term{i}")
            nodes=graph.find_entity(name.strip(),graph.RANGES[pred]) if name.strip() else []
            labels={n["id"]:n["type"]+" · "+n["label"]+" · "+n["id"][:6] for n in nodes}
            key=c.selectbox("Thực thể",list(labels),format_func=labels.get,key=f"node{i}")
            if key:
                conditions.append(api.Condition(predicate=pred,entity_id=key))
                terms.append(next(n["label"] for n in nodes if n["id"]==key))
        query=" ".join(terms) if len(conditions)==count else ""
    else:
        query=st.text_input("Tìm theo quan hệ",placeholder="Những bài nào đánh giá trên KITTI?")
    filters=graph_filters("relations")
    if not query.strip():
        return
    req=api.GraphSearch(query=query,operator=operator,conditions=conditions,filters=filters)
    if st.button("Tìm bài theo quan hệ",type="primary"):
        with st.spinner("Đang kiểm tra bằng chứng…"):
            st.session_state.kg_result=(req.model_dump(),api.graph_search(req))
    saved=st.session_state.get("kg_result")
    if not saved or saved[0]!=req.model_dump():
        return
    data=saved[1]
    for warning in data["warnings"]:
        st.caption(warning)
    st.markdown("**Đã xác nhận theo đồ thị**")
    if not data["confirmed"]:
        st.caption("Chưa xác nhận được bài đáp ứng các điều kiện đã chọn.")
    for i,item in enumerate(data["confirmed"]):
        paper_button(item["paper_id"],f"confirmed{i}",item["title"])
        pick_button(item["paper_id"],item["title"],f"confirmed{i}")
        for j,rel in enumerate(item["matched_relations"]):
            prefix=f"Điều kiện {rel['condition_index']+1} · " if len(data["plan"]["conditions"])>1 else ""
            with st.expander(prefix+rel["predicate"]+" · "+rel["entity"]):
                if rel.get("result_model") and rel.get("result_metric") and rel.get("result_value"):
                    st.text(f"{rel['result_model']} · {rel['result_metric']} = {rel['result_value']}")
                if rel.get("page_start"):
                    st.caption(f"Trang {rel['page_start']}")
                st.text(rel["evidence_text"])
                st.button("Mở mục gốc",key=f"rel{i}-{j}",on_click=open_source,
                          args=(item["paper_id"],rel["section_id"]))
    st.markdown("**Liên quan về nội dung · chưa xác nhận quan hệ**")
    for i,item in enumerate(data["related"]):
        paper_button(item["paper_id"],f"related-hit{i}",item["paper_title"])
        pick_button(item["paper_id"],item["paper_title"],f"related{i}")
        st.caption({"VECTOR_RELATED":"Gần nghĩa","GRAPH_RELATED":"Có thực thể chung",
                    "KEYWORD_RELATED":"Trùng từ khóa"}[item["relation_status"]])


def explorer(pid):
    query = st.text_input("Tìm thực thể",placeholder="BERT, ImageNet…")
    nodes = graph.entities(query.strip()) if query.strip() else []
    options = {n["id"]: n["type"]+" · "+n["label"] for n in nodes}
    if pid:
        options[pid] = api.paper(pid)["title"]
    if not options:
        st.caption("Chọn bài từ kết quả tìm kiếm hoặc nhập tên thực thể để xem liên kết.")
        return
    root = st.selectbox("Điểm bắt đầu", list(options),format_func=options.get)
    hops = st.radio("Số bước", [1,2], horizontal=True)
    kinds=st.multiselect("Loại quan hệ",sorted(graph.RELATIONS))
    filters=graph_filters("explore")
    data = graph.neighbors(root,depth=hops,limit=30,kinds=kinds,filters=filters)
    labels = {n["id"]: n["type"]+" · "+n["label"] for n in data["nodes"]}
    if data["truncated"]:
        st.caption("Chỉ hiển thị một phần đồ thị. Chọn nút khác để mở rộng.")
    if not data["edges"]:
        st.info("Chưa có liên kết trong phạm vi này.")
        return
    with st.expander("Chọn một nút để mở rộng"):
        chosen = st.selectbox("Nút liên kết",[n for n in labels if n != root],
                              format_func=labels.get,index=None,placeholder="Chọn nút để xem các liên kết")
        if chosen:
            data = graph.neighbors(chosen,depth=hops,limit=30,kinds=kinds,filters=filters)
            labels = {n["id"]: n["type"]+" · "+n["label"] for n in data["nodes"]}
            if data["truncated"]:
                st.caption("Đã giới hạn số liên kết hiển thị.")
    q = json.dumps
    dot = ['digraph { rankdir=LR; node [shape=box style=rounded];']
    for n in data["nodes"]:
        color = {"Paper":"#00776e","Model":"#415ac4","Dataset":"#a56408","Task":"#a33675",
                 "Author":"#445069","Method":"#7348b5","Concept":"#43832a"}[n["type"]]
        dot.append(f'{q(n["id"])} [label={q(labels[n["id"]][:44],ensure_ascii=False)} color="{color}"];')
    for e in data["edges"]:
        dot.append(f'{q(e["source"])} -> {q(e["target"])} [label={q(e["type"])}];')
    st.graphviz_chart("\n".join(dot+["}"]))
    papers = [n for n in data["nodes"] if n["type"]=="Paper"]
    if papers:
        with st.expander(f"Chọn bài từ đồ thị · {len(papers)} bài"):
            for n in papers:
                left,right = st.columns([3,1])
                with left:
                    paper_button(n["id"],"graph-"+n["id"],n["label"])
                with right:
                    pick_button(n["id"],n["label"],"graph-"+n["id"])
    for i,e in enumerate(data["edges"]):
        with st.expander(f'{labels[e["source"]]} → {e["type"]} → {labels[e["target"]]}'):
            for ev in e["evidence"]:
                st.caption(ev.get("paper_title","")+" · "+ev.get("claim_status",""))
                st.text(ev.get("text") or ev.get("paper_id",""))
                if ev.get("page_start"):
                    st.caption(f'Trang {ev["page_start"]}')
                if ev.get("section_id"):
                    st.button("Mở đoạn nguồn", key="ev"+ev["edge_id"], on_click=open_source,
                              args=(ev["paper_id"],str(ev["section_id"])))
            for side in ("source","target"):
                node = e[side]
                if labels[node].startswith("Paper ·"):
                    paper_button(node,"node"+str(i)+side,labels[node])

def response(result, key, group=None):
    st.markdown(result["answer"])
    if group:
        cited = {s["paper_id"] for s in result.get("sources",[]) if s.get("cited")}
        st.caption(f"Đã trích dẫn {len(cited.intersection(group))}/{len(group)} bài trong nhóm.")
        for pid,title in group.items():
            if pid not in cited:
                st.caption("Chưa có trích dẫn · "+title)
    for warning in result.get("warnings", []):
        st.caption(warning)
    for region in result.get("regions") or []:
        if region.get("page") and region.get("quote"):
            with st.expander(f'Trang {region["page"]} · Trích đoạn PDF'):
                st.text(region["quote"])
    for ev in result.get("sources", []):
        page = f' · Trang {ev["page_start"]}' if ev.get("page_start") else ""
        kind = "Trích dẫn" if ev.get("cited") else "Đoạn tìm được"
        with st.expander(f'{kind} {ev["source_id"]} · {ev["paper_title"]}{page}'):
            if result.get("answer_method")=="graph":
                st.caption("Đã xác nhận" if ev.get("relation_status")=="GRAPH_CONFIRMED" else "Chỉ liên quan")
            st.caption(ev.get("heading_path",""))
            st.text(ev["content"])
            if ev.get("section_id"):
                st.button("Mở mục gốc",key=f"open-{key}-{ev['source_id']}",
                          on_click=open_source,args=(ev["paper_id"],str(ev["section_id"])))
            if (ev.get("source_url") or "").startswith(("http://","https://")):
                st.link_button("Mở nguồn",ev["source_url"])


def open_source(pid, sid):
    st.session_state["toc"+pid] = sid
    navigate("Chi tiết", pid)


def research(pid,sid,open_thread,model_name):
    from .retrieval import chat
    group = None
    if isinstance(pid,list):
        group = {p:api.paper(p)["title"] for p in pid}
        st.markdown(f"**Hỏi trong nhóm {len(group)} bài**")
        for title in group.values():
            st.write("• "+title)
        if st.checkbox("Đối chiếu kết quả thực nghiệm có nguồn",key=f"experiments_{sid}"):
            columns=dict(paper="Bài báo",dataset="Tập dữ liệu và phiên bản",result_model="Mô hình",
                         result_metric="Chỉ số",result_value="Giá trị",data_split="Phân tập",
                         experiment_conditions="Điều kiện",page_start="Trang",chunk_id="Mã đoạn",evidence_text="Bằng chứng")
            st.caption("Mỗi dòng dựa trên một bằng chứng riêng. Chỉ so sánh khi cùng phiên bản dữ liệu, phân tập, chỉ số và điều kiện.")
            try:
                observations=list(graph.experiment_rows(group))
            except Exception:
                st.caption("Chưa truy cập được đồ thị. Bạn vẫn có thể hỏi trên nhóm bài đã chọn.")
            else:
                st.dataframe([{label:str(row[k]) if row.get(k) is not None else "Chưa xác định"
                               for k,label in columns.items()} for row in observations],hide_index=True)
        st.caption("Thử hỏi “So sánh phương pháp, dữ liệu và hạn chế của các bài này.”")
        st.button("Hỏi trên toàn kho",on_click=navigate,args=("Hỏi đáp",))
    elif pid:
        title = api.paper(pid)["title"]
        if sid:
            title += " · "+api.section(UUID(sid))["heading_path"]
        st.caption(title)
        st.button("Hỏi trên toàn kho",on_click=navigate,args=("Hỏi đáp",))
    else:
        st.caption("Phạm vi · Toàn bộ bài đã xuất bản trong chỉ mục mới")
    scope = scope_of(pid,sid)
    thread,past,busy = open_thread(scope)
    history = []
    for index,(prompt,_,answer) in enumerate(past):
        st.chat_message("user").write(prompt)
        with st.chat_message("assistant"):
            if answer:
                response(answer,index,group)
                history.append(dict(question=prompt,answer=answer["answer"]))
            else:
                st.caption("Đang xử lý…")
    question = st.chat_input("Đặt câu hỏi nghiên cứu…",disabled=busy,key="research"+thread,max_chars=2000)
    if question and question.strip():
        st.chat_message("user").write(question)
        turn = conversations.begin(scope,thread,question,model_name)
        filters = {"paper_ids":list(group) if group else [pid]} if pid else {}
        if sid:
            filters["section_ids"] = [sid]
        with st.chat_message("assistant"), st.spinner("Đang đối chiếu tài liệu…"):
            try:
                result = chat(question,filters,mode="detail" if group else "auto",
                              history=history[-4:],model_name=model_name)
            except Exception:
                result = {"answer":"Chưa thể trả lời. Kiểm tra kết nối dịch vụ hoặc chuyển sang Kho tài liệu."}
            conversations.finish(turn,result)
            response(result,len(past),group)
        st.rerun()


def workspace(open_thread,model_name):
    st.subheader("Khám phá nghiên cứu")
    ss = st.session_state
    pid,sid = json.loads(ss.get("research_scope",scope_of()).split(":",1)[1])
    views = ["Tìm bài","Tìm nội dung","Đồ thị","Tìm quan hệ","Hỏi đáp"]
    if pid and not isinstance(pid,list):
        views.append("Chi tiết")
    view = st.radio("Công cụ",views,key="research_view",horizontal=True,label_visibility="collapsed")
    try:
        if view!="Hỏi đáp" or ss.get("research_picks"):
            selection()
        if view=="Chi tiết":
            detail(pid)
        elif view=="Tìm quan hệ":
            graph_search()
        elif view=="Đồ thị":
            explorer(pid if isinstance(pid,str) else "")
        elif view=="Hỏi đáp":
            research(pid,sid,open_thread,model_name)
        else:
            lookup(view)
            if view=="Tìm bài":
                with st.expander("Thêm PDF vào kho nghiên cứu chung"):
                    st.caption("Chỉ thêm tài liệu bạn muốn chia sẻ trong kho. PDF cá nhân vẫn ở mục Hỏi PDF.")
                    file = st.file_uploader("Tệp PDF",type="pdf",key="structured_upload")
                    title = st.text_input("Tiêu đề bài báo")
                    if st.button("Thêm vào kho", disabled=not file or not title.strip()):
                        from .ingest import upload
                        with st.spinner("Đang xử lý và lập chỉ mục…"):
                            new_pid = upload(file.getvalue(),title.strip())
                        st.success("Đã lập chỉ mục. Đồ thị sẽ cập nhật ở lần xử lý tiếp theo.")
                        paper_button(new_pid,"new_paper")
    except ValueError:
        st.info("Hãy kiểm tra lại từ khóa, bộ lọc hoặc tài liệu.")
    except Exception:
        st.warning("Chức năng này tạm thời chưa sẵn sàng. Bạn có thể tiếp tục dùng Kho tài liệu hoặc Hỏi PDF.")
