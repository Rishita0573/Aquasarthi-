import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import openai

# --- Load dataset ---
df = pd.read_csv("aquasarthi_demo_data.csv")

# --- OpenAI Setup ---
openai.api_key = "YOUR_OPENAI_API_KEY"  # Replace with your real key

# --- Streamlit UI ---
st.set_page_config(page_title="AquaSarthi", page_icon="💧", layout="wide")
st.title("💧 AquaSarthi - AI Groundwater Assistant")

st.write("Ask me about groundwater recharge, extraction, or category for a location and year!")

question = st.text_input("Type your question here:")

if st.button("Ask") and question:
    # Naive CSV lookup (demo mode)
    matched_row = None
    for _, row in df.iterrows():
        if str(row["Location"]).lower() in question.lower() and str(row["Year"]) in question:
            matched_row = row
            break

    if matched_row is not None:
        context = f"""
        Location: {matched_row['Location']}
        Year: {matched_row['Year']}
        Recharge: {matched_row['Recharge']}
        Extraction: {matched_row['Extraction']}
        Stage: {matched_row['Stage']}
        Category: {matched_row['Category']}
        """
    else:
        context = "No exact match found in dataset. Respond generally."

    # --- AI Answer ---
    prompt = f"""
    You are AquaSarthi, an AI groundwater assistant for India.
    Question: {question}
    Context: {context}
    Answer in 2-3 sentences in a clear and friendly tone.
    """
    response = openai.Completion.create(
        model="gpt-3.5-turbo-instruct",
        prompt=prompt,
        max_tokens=150
    )
    answer = response["choices"][0]["text"].strip()

    st.subheader("🤖 AquaSarthi says:")
    st.write(answer)

    # --- Chart if data found ---
    if matched_row is not None:
        fig, ax = plt.subplots()
        ax.bar(["Recharge", "Extraction"],
               [matched_row["Recharge"], matched_row["Extraction"]],
               color=["skyblue", "orange"])
        ax.set_title(f"Recharge vs Extraction ({matched_row['Location']} - {matched_row['Year']})")
        st.pyplot(fig)
