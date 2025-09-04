# app.py
# Simple journaling app I hacked together.
# Lets me jot down thoughts, tag them, track mood, and see some quick trends.
# Stores everything locally in a JSON file, nothing fancy.

import streamlit as st
import json
from pathlib import Path
import datetime as dt
import re
from collections import Counter
import pandas as pd

DATA_FILE = Path("journal_data.json")

# save and load

def load_data():
    if not DATA_FILE.exists():
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        # make sure we got a list of dicts, not junk
        if not isinstance(data, list) or (data and not isinstance(data[0], dict)):
            return []
        return data
    except Exception:
        return []

def save_data(entries):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)

# keywords

_STOP = set("""
a an the and or but if then than so because about above after again against all am
is are was were be been being having have has had do does did doing down during each
few for from further here there how i me my we our you your he she it they them
his her their what which who whom this that these those on in into out over under
to of at by with as up off out own same s t can will just don don should now
""".split())

def grab_keywords(text, top_k=8):
    words = [w.lower() for w in re.findall(r"[A-Za-z']+", text)]
    words = [w for w in words if w not in _STOP and len(w) > 2]
    freq = Counter(words)
    return [w for w, _ in freq.most_common(top_k)]

# sentiment

_POS = {"calm","happy","grateful","excited","proud","energized","confident","joy","love","win","progress","good","great","positive","relaxed"}
_NEG = {"stressed","anxious","tired","angry","sad","upset","overwhelmed","worried","lost","bad","worse","negative","frustrated","burnout","exhausted"}

def quick_sentiment(text):
    toks = [w.lower() for w in re.findall(r"[A-Za-z']+", text)]
    p = sum(1 for w in toks if w in _POS)
    n = sum(1 for w in toks if w in _NEG)
    if p == 0 and n == 0:
        return 0.0
    return (p - n) / max(1, (p + n))

def mood_label(score):
    if score > 0.2:
        return "POSITIVE"
    if score < -0.2:
        return "NEGATIVE"
    return "NEUTRAL"

# ----------------- helpers -----------------

def suggest_prompt(last_entry):
    if not last_entry:
        return "Write down one thing from today that actually mattered."
    s = float(last_entry.get("sentiment_score", 0.0))
    ks = last_entry.get("keywords", [])
    mood = int(last_entry.get("mood", 3))
    topic = ks[0] if ks else "today"
    if s <= -0.2 or mood <= 2:
        return f"{topic} felt rough. What’s one small thing that could make tomorrow better?"
    if s >= 0.2 or mood >= 4:
        return f"{topic} went well. What worked, and how can you get more of that?"
    return f"Looking back on {topic}, what did you learn about yourself?"

def calc_streak(entries):
    if not entries:
        return 0
    dates = {e["date"] for e in entries}
    today = dt.date.today()
    streak = 0
    while today.isoformat() in dates:
        streak += 1
        today -= dt.timedelta(days=1)
    return streak

# streamlit ui

st.set_page_config(page_title="Journal", layout="centered")
if "entries" not in st.session_state:
    st.session_state.entries = load_data()

st.title("Journal App")

# sidebar for saving/loading
with st.sidebar:
    st.header("Data")
    if st.button("Save"):
        save_data(st.session_state.entries)
        st.success("Saved")
    if st.button("Load"):
        st.session_state.entries = load_data()
        st.success("Loaded")
    if st.session_state.entries:
        df = pd.DataFrame(st.session_state.entries)
        st.download_button(
            "Export CSV",
            df.to_csv(index=False).encode("utf-8"),
            file_name="journal.csv",
            mime="text/csv",
        )
    st.caption("Everything is stored in a JSON file right here. No cloud, no servers.")

# suggested prompt
last = st.session_state.entries[-1] if st.session_state.entries else None
prompt_text = suggest_prompt(last)
with st.expander("Need a prompt?"):
    st.write(prompt_text)
    if st.button("Use prompt"):
        st.session_state["draft"] = prompt_text

# entry form
st.subheader("New Entry")
col1, col2 = st.columns([3, 1])

with col1:
    entry_text = st.text_area(
        "Notes",
        value=st.session_state.get("draft", ""),
        height=180,
        placeholder="Type your thoughts here...",
    )
with col2:
    mood_val = st.slider("Mood", 1, 5, 3)
    tags = st.multiselect("Tags", ["work","health","relationships","money","school","friends","travel"])

entry_date = st.date_input("Date", value=dt.date.today())

if st.button("Save Entry"):
    txt = entry_text.strip()
    if not txt:
        st.warning("Nothing written yet.")
    else:
        score = quick_sentiment(txt)
        entry = {
            "date": entry_date.isoformat(),
            "text": txt,
            "mood": int(mood_val),
            "tags": tags,
            "keywords": grab_keywords(txt),
            "sentiment_score": score,
            "sentiment_label": mood_label(score),
            "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        }
        st.session_state.entries.append(entry)
        if "draft" in st.session_state:
            del st.session_state["draft"]
        st.success("Saved.")

# overview
if not st.session_state.entries:
    st.info("No entries yet. Write your first one above.")
else:
    st.markdown("---")
    st.subheader("Overview")

    entries = sorted(st.session_state.entries, key=lambda e: e["date"])
    df = pd.DataFrame(entries)

    # streak
    st.write(f"🔥 Streak: **{calc_streak(entries)}** day(s)")

    # sentiment chart
    sent = df.groupby("date", as_index=False)["sentiment_score"].mean()
    sent = sent.rename(columns={"date":"Date","sentiment_score":"Sentiment"}).set_index("Date")
    st.write("Sentiment over time")
    st.line_chart(sent)

    # mood chart
    mood = df.groupby("date", as_index=False)["mood"].mean()
    mood = mood.rename(columns={"date":"Date","mood":"Mood"}).set_index("Date")
    st.write("Mood over time")
    st.line_chart(mood)

    # themes
    all_kws = []
    for row in df["keywords"]:
        if isinstance(row, list):
            all_kws.extend(row)
    if all_kws:
        top = Counter(all_kws).most_common(8)
        tdf = pd.DataFrame(top, columns=["Theme","Count"]).set_index("Theme")
        st.write("Top themes")
        st.bar_chart(tdf)
