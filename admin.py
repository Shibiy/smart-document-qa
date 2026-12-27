"""Admin dashboard: users, uploads and questions."""
import streamlit as st

import db
import theme  


def show():
    st.title("Admin dashboard")
    st.caption("Overview of accounts, uploaded documents and questions asked.")
    users = db.all_users()
    uploads = db.all_uploads()
    history = db.all_history()

    c1, c2, c3 = st.columns(3)
    c1.markdown(theme.stat_card("Users", len(users), "users"), unsafe_allow_html=True)
    c2.markdown(theme.stat_card("Documents uploaded", len(uploads), "upload"), unsafe_allow_html=True)
    c3.markdown(theme.stat_card("Questions asked", len(history), "question"), unsafe_allow_html=True)

    st.subheader("Recent activity")
    col_q, col_u = st.columns(2)
    col_q.markdown(theme.activity_card(
        "Latest questions", "question",
        [(r["Question"], [r["User"], r["Documents"], r["Time"]])
         for _, r in history.head(5).iterrows()],
        "No questions asked yet."), unsafe_allow_html=True)
    col_u.markdown(theme.activity_card(
        "Latest uploads", "upload",
        [(r["File"], [r["User"], f'{r["Pages"]} pages', r["Time"]])
         for _, r in uploads.head(5).iterrows()],
        "No documents uploaded yet."), unsafe_allow_html=True)

    tab_users, tab_uploads, tab_history, tab_charts = st.tabs(
        ["Users", "Uploads", "Question history", "Charts"])

    with tab_users:
        st.caption("All registered accounts.")
        st.dataframe(users)

    with tab_uploads:
        if uploads.empty:
            st.info("No documents uploaded yet.")
        else:
            st.caption("Documents uploaded by all users, newest first.")
            st.dataframe(uploads)

    with tab_history:
        if history.empty:
            st.info("No questions asked yet.")
        else:
            st.caption("Questions asked by all users, newest first.")
            pick_col, dl_col = st.columns([3, 1], vertical_alignment="bottom")
            with pick_col:
                who = st.selectbox("Show questions from", ["Everyone"] + sorted(history["User"].unique()))
            shown = history if who == "Everyone" else history[history["User"] == who]
            st.dataframe(shown)
            with dl_col:
                st.download_button("Download as CSV", shown.to_csv(index=False),
                                   file_name="question_history.csv", mime="text/csv")

    with tab_charts:
        if history.empty:
            st.info("Charts appear after some questions are asked.")
        else:
            ch1, ch2 = st.columns(2)
            with ch1:
                st.subheader("Questions per user")
                st.bar_chart(history.groupby("User").size(), color="#6D8BFF", height=320)
            with ch2:
                st.subheader("Questions per day")
                st.line_chart(history.assign(Day=history["Time"].str[:10]).groupby("Day").size(),
                              color="#A78BFA", height=320)
