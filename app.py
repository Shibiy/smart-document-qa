import os
import re
import streamlit as st
from dotenv import load_dotenv

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_classic.chains import ConversationalRetrievalChain
from langchain_community.vectorstores import FAISS

from sentence_transformers import CrossEncoder

from components.pdf_handler import process_multiple_pdfs
from components.doc_handler import process_documents  # PDFs, scanned PDFs, Word, images
from components.llm_handler import get_llm
from components.memory_handler import get_memory

import admin   # NEW: admin dashboard
import auth    # NEW: login and register
import db      # NEW: SQLite database
import extras  # NEW: statistics, summary, compare and quiz
import theme   # NEW: global UI styling

load_dotenv()

os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150


if "qa_chain" not in st.session_state:
    st.session_state.qa_chain = None
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []


@st.cache_resource
def get_embedding_model():
    return HuggingFaceEmbeddings(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        cache_folder="./models/embeddings"
    )


@st.cache_resource
def get_cross_encoder():
    return CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")


def get_text_splitter():
    return RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ".", " "]
    )


def normalize_section_headers(text: str) -> str:
    text = re.sub(r'\n(?=\d+\.\s+)', '\n\n', text)
    text = re.sub(r'\n(?=(Introduction|Abstract|Conclusion|References|Appendix))',
                  r'\n\n', text, flags=re.IGNORECASE)
    return text


def create_qa_chain(documents, embedding_model):
    text_splitter = get_text_splitter()

    for doc in documents:
        doc.page_content = normalize_section_headers(doc.page_content)

    splits = text_splitter.split_documents(documents)

    if not splits:
        return None

    vector_store = FAISS.from_documents(
        documents=splits,
        embedding=embedding_model
    )

    qa_chain = ConversationalRetrievalChain.from_llm(
        llm=get_llm(use_cloud=True),
        retriever=vector_store.as_retriever(search_kwargs={"k": 15}),
        memory=get_memory(),
        return_source_documents=True,
        output_key="answer",
    )

    return qa_chain


def format_chat_history(chat_history: list) -> str:
    return "\n".join([f"User: {q}\nAssistant: {r}" for q, r, a, _ in chat_history])


def re_rank_results(query, cross_encoder):
    retriever = st.session_state.qa_chain.retriever
    docs = retriever.invoke(query)
    every_chunk = list(retriever.vectorstore.docstore._dict.values())

    # If the question names a page (and maybe a file), search only those chunks
    page_match = re.search(r"page\s*(?:no\.?|number)?\s*(\d+)", query, re.IGNORECASE)
    if page_match:
        page = int(page_match.group(1))
        page_docs = [d for d in every_chunk if d.metadata.get("page") == page]
        named = [d.metadata.get("doc_name") for d in every_chunk
                 if re.sub(r"\.(pdf|docx|png|jpe?g)$", "", d.metadata.get("doc_name", "").lower()) in query.lower()]
        if named:
            page_docs = [d for d in page_docs if d.metadata.get("doc_name") in named]
        if page_docs:
            docs = page_docs

    # If the question names a numbered item (program 2, experiment 3 ...), add chunks that contain it
    item = re.search(
        r"\b(program|experiment|exercise|question|practical|assignment|unit|chapter|section)\s*(?:no\.?|number)?\s*(\d+)",
        query, re.IGNORECASE)
    if item:
        pattern = re.compile(
            rf"{item.group(1)}\s*(?:no\.?|number)?\s*0*{item.group(2)}\b", re.IGNORECASE)
        hits = [d for d in every_chunk if pattern.search(d.page_content)][:20]
        docs = hits + [d for d in docs if d not in hits]

    pairs = [(query, doc.page_content) for doc in docs]
    scores = cross_encoder.predict(pairs)
    ranked_docs_with_scores = sorted(
        zip(scores, docs),
        key=lambda x: x[0],
        reverse=True
    )
    top_docs_with_scores = ranked_docs_with_scores[:6]

    context = "\n\n".join(
        [doc.page_content for _, doc in top_docs_with_scores])
    prompt = f"""You are a helpful assistant that answers questions based on the provided document excerpts and chat history.\n\n
    Chat History:\n{format_chat_history(st.session_state.chat_history[-2:])}\n\n
    Context:\n{context}\n\nQuestion:\n{query} \n\n
    Answer in a clear and concise manner using the most relevant context and chat history. Use the chat history for extracting entities and aspects.
    """
    result = st.session_state.qa_chain.invoke({"question": prompt})

    return result, top_docs_with_scores


def show_extra_tools(documents, username):
    """NEW: Statistics, Summary, Compare, Quiz and History tabs."""
    texts = extras.doc_texts(documents)
    names = list(texts.keys())

    with st.expander("Statistics, summary, compare, quiz and history"):
        tab_stats, tab_sum, tab_cmp, tab_quiz, tab_hist = st.tabs(
            ["Statistics", "Summary", "Compare", "Quiz", "My history"])

        with tab_stats:
            st.dataframe(extras.doc_stats(documents))
            pick_s = st.selectbox("Most common words in", names, key="stat_doc")
            st.bar_chart(extras.top_words(texts[pick_s]))

        with tab_sum:
            theme.tool_header("Document summary",
                              "Pick a document and generate an overview with key points.")
            src_col, out_col = st.columns([2, 3], gap="large")
            with src_col:
                with theme.panel("sum-source"):
                    theme.section_label("Source document")
                    pick = st.selectbox("Document", names, key="sum_doc")
                    sum_clicked = st.button("Summarize", key="sum_btn",
                                            type="primary", use_container_width=True)
            with out_col:
                theme.section_label("Result")
                with theme.panel("sum-result"):
                    if sum_clicked:
                        with st.spinner("Reading... long documents can take a minute or two"):
                            try:
                                theme.render_summary(extras.summarize(texts[pick]))
                            except Exception as e:
                                st.error(f"Could not summarize: {e}")
                    else:
                        theme.result_placeholder("Your summary will appear here.")

        with tab_cmp:
            if len(names) >= 2:
                theme.tool_header("Compare documents",
                                  "Choose two documents to see what they share and where they differ.")
                col_a, col_vs, col_b = st.columns([10, 1, 10], vertical_alignment="center")
                with col_a:
                    with theme.panel("cmp-doc-a"):
                        theme.section_label("Document A", "a")
                        a = st.selectbox("Document A", names, key="cmp_a",
                                         label_visibility="collapsed")
                with col_vs:
                    theme.vs_badge()
                with col_b:
                    with theme.panel("cmp-doc-b"):
                        theme.section_label("Document B", "b")
                        b = st.selectbox("Document B", names, index=1, key="cmp_b",
                                         label_visibility="collapsed")
                cmp_clicked = st.button("Compare", key="cmp_btn",
                                        type="primary", use_container_width=True)
                theme.section_label("Comparison result")
                with theme.panel("cmp-result"):
                    if cmp_clicked:
                        with st.spinner("Comparing..."):
                            try:
                                theme.render_comparison(extras.compare(texts[a], texts[b]))
                            except Exception as e:
                                st.error(f"Could not compare: {e}")
                    else:
                        theme.result_placeholder("Choose two documents and click Compare.")
            else:
                st.info("Upload at least two documents to compare.")

        with tab_quiz:
            theme.tool_header("Quiz", "Test your understanding of a document.")
            with theme.panel("quiz-setup"):
                doc_col, num_col = st.columns([2, 1])
                with doc_col:
                    pick_q = st.selectbox("Document", names, key="quiz_doc")
                with num_col:
                    num_q = st.number_input("Number of questions", min_value=1, max_value=20,
                                            value=5, step=1, key="quiz_n")
                if st.button("Make quiz", key="quiz_btn", type="primary", use_container_width=True):
                    with st.spinner("Writing questions..."):
                        try:
                            st.session_state.quiz = extras.make_quiz(texts[pick_q], int(num_q))
                        except Exception as e:
                            st.error(f"Could not make the quiz: {e}")
            theme.quiz_progress(st.session_state.get("quiz", []), st.session_state)
            for i, q in enumerate(st.session_state.get("quiz", [])):
                with theme.panel(f"quiz-card-{i}"):
                    choice = st.radio(f"{i+1}. {q['question']}", q["options"],
                                      index=None, key=f"quiz_q{i}")
                    if choice is not None:
                        if q["options"].index(choice) == q["answer"]:
                            st.success("Correct. " + q.get("explanation", ""))
                        else:
                            st.error("Not quite. " + q.get("explanation", ""))

        with tab_hist:
            history = db.get_history(username)
            if history.empty:
                st.info("Your questions will appear here.")
            else:
                st.dataframe(history)


def main():
    st.set_page_config(page_title="Smart Document Q&A",
                       page_icon="📄", layout="wide")
    theme.apply_theme()  # global look and feel (assets/style.css)

    user = auth.require_login()  # NEW: nothing below runs until someone is logged in
    username = user["username"]

    with st.sidebar:
        theme.sidebar_brand()  # logo + project name (display only)
        auth.account_box(user)
        page = "Chat"
        if user["is_admin"]:
            page = st.radio("Page", ["Chat", "Admin dashboard"], horizontal=True)

    if page == "Admin dashboard":
        admin.show()
        return

    col1, col2 = st.columns([6, 1], vertical_alignment="bottom")
    with col1:
        st.title("Smart Document Q&A")
    with col2:

        if st.button("New Chat", use_container_width=True):
            st.session_state.chat_history = []
            if st.session_state.get("qa_chain"):
                st.session_state.qa_chain.memory.clear()
        # st.rerun()

    embedding_model = get_embedding_model()
    cross_encoder = get_cross_encoder()

    with st.sidebar:
        st.subheader("Upload Documents")

        uploaded_files = st.file_uploader(
            "Choose document files (Max 5)", type=["pdf", "docx", "png", "jpg", "jpeg"],
            accept_multiple_files=True)

        if len(uploaded_files) > 5:
            st.warning("Please upload a maximum of 5 files at a time.")
            uploaded_files = uploaded_files[:5]

        if uploaded_files:
            current = [(f.name, f.size) for f in uploaded_files]
            if st.session_state.get("uploaded_signature") != current:
                st.session_state.uploaded_signature = current
                st.session_state.uploaded_files = uploaded_files
                st.session_state.processed_documents = None
                st.session_state.qa_chain = None
                st.session_state.chat_history = []
                st.session_state.pop("quiz", None)

    if uploaded_files:
        # chat bar is created FIRST so it is visible while documents are still processing
        question = st.chat_input("Ask a question about your document...")
        try:
            if st.session_state.processed_documents is None:
                with st.spinner('Processing documents...'):
                    documents = process_documents(uploaded_files)

                    if not documents:
                        st.warning("No text found in the uploaded files.")
                        return

                    st.session_state.processed_documents = documents

                    # NEW: remember the upload in the database
                    for _, row in extras.doc_stats(documents).iterrows():
                        db.log_upload(username, row["Document"], int(row["Pages"]))

            documents = st.session_state.processed_documents

            theme.document_strip(uploaded_files)  # display only: files being analysed

            show_extra_tools(documents, username)  # NEW

            if "qa_chain" not in st.session_state or st.session_state.qa_chain is None:
                with st.spinner("Preparing your documents for questions..."):
                    st.session_state.qa_chain = create_qa_chain(
                        documents, embedding_model)

            if st.session_state.qa_chain:
                top_docs_with_scores = None
                if question:
                    with st.spinner("Thinking..."):
                        result, top_docs_with_scores = re_rank_results(
                            question, cross_encoder)
                        raw_answer = result["answer"]
                        answer_text = raw_answer
                        sources = result.get("source_documents", [])
                        if sources:
                            cited_docs = ", ".join(set(doc.metadata.get(
                                "doc_name", "Unknown") for doc in sources))
                            answer_text += f"\n\n**Sources cited**: {cited_docs}"

                        st.session_state.chat_history.append(
                            (question, raw_answer, answer_text, sources))

                        # NEW: save the question and answer in the user's history
                        doc_names = ", ".join(sorted({d.metadata.get("doc_name", "Unknown")
                                                      for d in documents}))
                        db.log_question(username, doc_names, question, raw_answer)

                for q, r, answer_text, sources in st.session_state.chat_history:
                    st.chat_message("user").markdown(q)
                    st.chat_message("assistant").markdown(answer_text)

                    if top_docs_with_scores:
                        with st.expander("View sources and relevance scores"):
                            for i, (score, doc) in enumerate(top_docs_with_scores):
                                doc_name = doc.metadata.get(
                                    "doc_name", "Unknown")
                                page = doc.metadata.get("page", "N/A")
                                st.markdown(
                                    f"**Source {i+1}:** {doc_name} (Page {page}) — Score: `{score:.2f}`")
                                st.code(
                                    doc.page_content[:100].strip(), language="markdown")

        except Exception as e:
            st.error(f"An error occurred: {str(e)}")
    else:
        theme.empty_state("Please upload documents in the sidebar to get started")


if __name__ == "__main__":
    main()
