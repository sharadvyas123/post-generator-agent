import streamlit as st
from datetime import datetime, timezone , timedelta
import json
import os
import uuid
from agent import generate_best_post , continue_after_human
from x_client import post_to_x
import sqlite3


@st.cache_resource
def get_db_conn():
    conn = sqlite3.connect(database="scheduled.db" , check_same_thread=False)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
          id TEXT PRIMARY KEY,
          platform TEXT NOT NULL,
          text TEXT NOT NULL,
          topic TEXT,
          tone TEXT,
          scheduled_for TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'scheduled',
          attempts INTEGER NOT NULL DEFAULT 0,
          last_error TEXT,
          result TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );
    """)
    conn.row_factory = sqlite3.Row 
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.commit()
    return conn

conn = get_db_conn()

DRAFTS_FILE = "drafts.json"
HISTORY_FILE = "publish_history.json"
IST = timezone(timedelta(hours=5 , minutes=30))

def load_json(path):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except:
                return []
    return []

def save_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)


def api_key_gate():
    st.title("🔐 Connect Your X (Twitter) Account")
    st.write("Enter your API credentials. These are used only for this session.")

    with st.form("api_keys_form"):
        api_key = st.text_input("API_KEY", type="password")
        api_key_secret = st.text_input("API_KEY_SECRET", type="password")
        access_token = st.text_input("ACCESS_TOKEN", type="password")
        access_token_secret = st.text_input("ACCESS_TOKEN_SECRET", type="password")

        submitted = st.form_submit_button("Continue")

        if submitted:
            if not all([api_key, api_key_secret, access_token, access_token_secret]):
                st.error("All fields are required.")
                return False

            st.session_state["x_keys"] = {
                "api_key": api_key,
                "api_key_secret": api_key_secret,
                "access_token": access_token,
                "access_token_secret": access_token_secret,
            }

            st.success("Connected successfully.")
            st.rerun()

    return False

if "x_keys" not in st.session_state:
    api_key_gate()
    st.stop()

# --- Streamlit page setup ---
st.set_page_config(page_title="Social Post Agent — Composer", page_icon="🧠", layout="wide")

st.title("🧠 Social Post Agent — Composer")
st.write("Generate short social posts from a single topic, review, edit, and publish with human approval. Local drafts, simple scheduling, and publish history included.")

# --- inputs ---
col_a, col_b = st.columns([3,1])
with col_a:
    topic = st.text_input("Topic / one-line description", placeholder="e.g. Indian developer life, product launch")
with col_b:
    tone = st.selectbox("Tone", ["casual", "informal", "formal", "meme", "sarcastic"], index=0)

max_iter = st.slider("Max optimization rounds", 1, 7, 3)
platform = st.selectbox("Platform", ["X (Twitter)"], index=0)  # extend later

# --- generate button ---
if st.button("✨ Generate"):
    if not topic or not topic.strip():
        st.warning("Enter a topic first.")
    else:
        with st.spinner("Generating..."):
            try:
                final_state = generate_best_post(topic=topic.strip(), tone=tone, max_iteration=max_iter)
                pending = final_state.get("pending_publish") or {
                    "post": final_state.get("post", ""),
                    "post_history": final_state.get("post_history", [])
                }
                st.session_state["pending_state"] = final_state
                st.session_state["pending_text"] = pending["post"]
                st.session_state["post_history"] = pending.get("post_history", [])
                st.success("Post generated. Review below.")
            except Exception as e:
                st.error(f"Error generating post: {e}")

# --- If a pending post exists show review UI ---
if "pending_text" in st.session_state:
    st.markdown("## Preview & Review")
    st.markdown("Edit the suggested post below. When ready, Approve & Publish or Save as Draft.")
    edited = st.text_area(
    "Editable preview",
    value=st.session_state["pending_text"],
    height=140,
    key=f"editor_{st.session_state.get('editor_version', 0)}"
)
    if "editor_version" not in st.session_state:
        st.session_state["editor_version"] = 0

    # char counter
    st.write(f"Characters: {len(edited)} / 240")

    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("✅ Approve & Publish"):
            # update state post and publish
            st.session_state["pending_state"]["post"] = edited
            # call publish only for selected platform
            if platform.startswith("X"):
                with st.spinner("Publishing to X..."):
                    result = post_to_x(edited , st.session_state["x_keys"])
                    # persist history
                    history = load_json(HISTORY_FILE)
                    entry = {
                        "platform": "x",
                        "text": edited,
                        "time": datetime.utcnow().isoformat()+"Z",
                        "result": result
                    }
                    history.insert(0, entry)
                    save_json(HISTORY_FILE, history)
                    if result.get("ok"):
                        st.success(f"Published! {result.get('url')}")
                        st.balloons()
                        # clear pending
                        st.session_state.pop("pending_text", None)
                        st.session_state.pop("pending_state", None)
                    else:
                        st.error(f"Publish failed: {result.get('error')}")
            else:
                st.error("Platform not implemented yet.")
    with col2:
        if st.button("💾 Save as Draft"):
            drafts = load_json(DRAFTS_FILE)
            drafts.insert(0, {
                "topic": st.session_state["pending_state"].get("topic"),
                "tone": st.session_state["pending_state"].get("tone"),
                "text": edited,
                "saved_at": datetime.utcnow().isoformat()+"Z"
            })
            save_json(DRAFTS_FILE, drafts)
            st.success("Saved to drafts.")
    with col3:
        with st.expander("⏰ Schedule Post"):
            st.write("Pick a date and time (your local time – IST).")

            scheduled_date = st.date_input("Schedule Date (IST)")
            scheduled_time = st.time_input("Schedule Time (IST)")

            if st.button("💾 Save Schedule"):
                # Combine date & time as IST
                dt_ist = datetime.combine(
                    scheduled_date,
                    scheduled_time
                ).replace(tzinfo=IST)

                # Convert IST → UTC
                dt_utc = dt_ist.astimezone(timezone.utc)

                job_id = str(uuid.uuid4())

                conn.execute("""
                    INSERT INTO jobs (
                        id, platform, text, topic, tone,
                        scheduled_for, status, attempts,
                        last_error, result, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 'scheduled', 0, NULL, NULL, ?, ?)
                """, (
                    job_id,
                    "x",
                    edited,
                    st.session_state["pending_state"].get("topic"),
                    st.session_state["pending_state"].get("tone"),
                    dt_utc.isoformat(),                       # ✅ UTC stored
                    datetime.now(timezone.utc).isoformat(),
                    datetime.now(timezone.utc).isoformat()
                ))

                conn.commit()

                st.success(
                    f"Scheduled for {dt_ist.strftime('%Y-%m-%d %H:%M')} IST "
                    f"({dt_utc.strftime('%H:%M')} UTC)"
                )


    st.divider()
    pending = st.session_state["pending_state"]
    can_revise = pending.get("revision_count", 0) < pending.get("max_revision", 2)

    with st.expander("✏ Request Revision"):
        if not can_revise:
            st.warning("Revision limit reached.")
        else:
            revision_query = st.text_area(
                "Describe what you want to change",
                placeholder="e.g. Add punchline, focus on X…",
                height=90
            )

            if st.button("🔁 Revise Post"):
                if not revision_query.strip():
                    st.error("Please enter a revision instruction.")
                else:
                    # 👇 inject intent
                    st.session_state["pending_state"]["human_action"] = "revision"
                    st.session_state["pending_state"]["query"] = revision_query

                    with st.spinner("Revising post..."):
                        new_state = continue_after_human(
                            st.session_state["pending_state"]
                        )

                    st.session_state["pending_state"] = new_state
                    st.session_state["pending_text"] = new_state["post"]
                    st.session_state["editor_version"] = st.session_state.get("editor_version", 0) + 1
                    st.session_state["post_history"] = new_state.get("post_history", [])

                    st.success("Revision applied.")
                    st.rerun()

    # show iteration history toggle
    if st.button("📜 Show iteration history"):
        history = st.session_state.get("post_history", []) or []
        if history:
            st.write("### Iterations")
            for i, p in enumerate(history, start=1):
                st.markdown(f"**v{i}:** {p}")
        else:
            st.write("_No history available_")

# --- Bottom panels: drafts / scheduled / publish history ---
st.markdown("---")
cols = st.columns(3)
with cols[0]:
    st.subheader("Drafts")
    drafts = load_json(DRAFTS_FILE)
    if not drafts:
        st.write("_No drafts saved_")
    else:
        for i, d in enumerate(drafts[:10], start=1):
            st.markdown(f"**{i}.** {d['topic']} — {d['tone']} — {d['saved_at']}")
            if st.button(f"Load draft {i}", key=f"load_draft_{i}"):
                st.session_state["pending_text"] = d["text"]
                st.session_state["pending_state"] = {"topic": d["topic"], "tone": d["tone"], "post": d["text"], "post_history": [d["text"]]}
                edited = st.text_area(
                    "Editable preview",
                    value=st.session_state["pending_text"],
                    height=140,
                    key=f"editor_{st.session_state.get('editor_version', 0)}"
                )

with cols[1]:
    st.subheader("Scheduled")
    sched = conn.execute("SELECT * FROM jobs WHERE status='scheduled'").fetchall()
    if not sched:
        st.write("_No scheduled posts_")
    else:
        for i, s in enumerate(sched[:10], start=1):
            st.markdown(f"**{i}.** {s['scheduled_for']} — {s['topic']} — {s['tone']}")

            if st.button(f"Remove schedule {i}", key=f"rm_sched_{s['id']}"):
                conn.execute("DELETE FROM jobs WHERE id = ?", (s["id"],))
                conn.commit()
                st.rerun()



with cols[2]:
    st.subheader("Publish history (recent)")
    history = load_json(HISTORY_FILE)
    if not history:
        st.write("_No published items yet_")
    else:
        for i, h in enumerate(history[:10], start=1):
            ok = "✅" if h["result"].get("ok") else "❌"
            meta = f"{h['time']} — {h['platform']}"
            st.markdown(f"**{i}.** {ok} {meta}")
            st.write(h["text"])
            if h["result"].get("ok"):
                st.markdown(f"[View]({h['result'].get('url')})")

st.markdown("---")
st.info("Notes: Scheduling is saved locally — you'll need a separate runner (cron or a small scheduler) to auto-publish. This UI keeps the human-in-the-loop flow: generate → edit → approve/publish.")
