# app.py
import streamlit as st
from agent import generate_best_post
from x_client import post_to_x

st.set_page_config(page_title="Meme Agent for X", page_icon="🤖")

st.title("🤖 Meme Agent for X")
st.write("Type a topic / one word. I’ll generate an optimized funny post and you can send it to X in one click.")

topic = st.text_input("💡 Topic / one-word description", placeholder="Indian developers life")

max_iter = st.slider("Max optimization rounds", min_value=1, max_value=7, value=5)

if st.button("✨ Generate post"):
    if not topic.strip():
        st.warning("Give me at least one word, bro 😅")
    else:
        with st.spinner("Thinking of the dankest take..."):
            final_state = generate_best_post(topic, max_iteration=max_iter)
            best_post = final_state["post"]
            st.session_state["best_post"] = best_post
            st.session_state["post_history"] = final_state["post_history"]

if "best_post" in st.session_state:
    st.subheader("🔍 Final post")
    edited_post = st.text_area(
        "You can still tweak it manually before posting 👇",
        st.session_state["best_post"],
        height=120,
    )

    col1, col2 = st.columns(2)
    with col1:
        if st.button("🚀 Post to X"):
            try:
                tweet_id = post_to_x(edited_post)
                st.success(f"Posted successfully! Tweet ID: {tweet_id}")
                st.markdown(f"[View on X](https://x.com/i/web/status/{tweet_id})")
            except Exception as e:
                st.error(f"Error posting to X: {e}")

    with col2:
        if st.button("📜 Show iteration history"):
            st.write("### All generated versions")
            for i, p in enumerate(st.session_state["post_history"], start=1):
                st.markdown(f"**Version {i}:** {p}")
