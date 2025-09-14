# app.py — AquaSarthi (offline, Hindi-aware, improved mapping & robustness)
import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import io
import base64
import random
from gtts import gTTS
from fpdf import FPDF
import re
import os

# ---------------------------
# Load demo data (CSV must be present)
# ---------------------------
DATA_FILE = "aquasarthi_demo_data.csv"
if not os.path.exists(DATA_FILE):
    st.error(f"Demo CSV not found: {DATA_FILE}. Put the CSV in the same folder as app.py")
    st.stop()

df = pd.read_csv(DATA_FILE)

# ---------------------------
# Page config / header
# ---------------------------
st.set_page_config(page_title="AquaSarthi 💧", page_icon="💧", layout="centered")
st.markdown("<h1 style='text-align:center;color:#0077b6;'>💧 AquaSarthi</h1>", unsafe_allow_html=True)
st.markdown("<p style='text-align:center;font-size:18px;'>AI-ready groundwater assistant (offline demo)</p>", unsafe_allow_html=True)

# ---------------------------
# Sidebar controls
# ---------------------------
lang_choice = st.sidebar.selectbox("🌍 Answer Language", ["English", "Hindi"])
dashboard_mode = st.sidebar.checkbox("📊 Show Dashboard")
voice_output = st.sidebar.checkbox("🔊 Enable Voice Answer")
weather_mode = st.sidebar.checkbox("🌦️ Show Weather Info (Mocked)")

# ---------------------------
# Session state
# ---------------------------
if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "assistant", "content": "Namaste 🙏, I am AquaSarthi. Ask about groundwater status or forecasts (English/Hindi)."}
    ]
if "latest_report" not in st.session_state:
    st.session_state.latest_report = None

# ---------------------------
# Utility helpers
# ---------------------------
DEVANAGARI_START = '\u0900'
DEVANAGARI_END = '\u097F'
dev_digits = {'०': '0', '१': '1', '२': '2', '३': '3', '४': '4', '५': '5', '६': '6', '७': '7', '८': '8', '९': '9'}

def contains_devanagari(text):
    return any(DEVANAGARI_START <= ch <= DEVANAGARI_END for ch in text)

def convert_devanagari_digits(s):
    return ''.join(dev_digits.get(ch, ch) for ch in s)

# Expanded Hindi -> English mapping (common spellings/variants)
HINDI_TO_ENG = {
    # Ambala variants
    "अंबाला": "Ambala", "अम्बाला": "Ambala", "अंबला": "Ambala",
    # Gurgaon / Gurugram
    "गुड़गाँव": "Gurgaon", "गुडगाँव": "Gurgaon", "गुरुग्राम": "Gurgaon", "गुड़गांव": "Gurgaon",
    # Bengaluru variants
    "बेंगलुरु": "Bengaluru", "बंगलुरु": "Bengaluru", "बैंगलोर": "Bengaluru", "बेंगलूरु": "Bengaluru",
    # Hyderabad
    "हैदराबाद": "Hyderabad", "हैदराबाद": "Hyderabad",
    # Chennai
    "चेन्नई": "Chennai", "मद्रास": "Chennai",
    # Delhi
    "दिल्ली": "Delhi", "नई दिल्ली": "Delhi", "नयी दिल्ली": "Delhi",
    # Lucknow
    "लखनऊ": "Lucknow",
    # Patna
    "पटना": "Patna",
    # Kolkata
    "कोलकाता": "Kolkata", "कोल्काता": "Kolkata",
    # Bhopal
    "भोपाल": "Bhopal",
    # Nagpur
    "नागपुर": "Nagpur",
    # Pune
    "पुणे": "Pune", "पुने": "Pune",
    # Ahmedabad
    "अहमदाबाद": "Ahmedabad",
    # Surat
    "सूरत": "Surat",
    # Mumbai
    "मुंबई": "Mumbai", "मुम्बई": "Mumbai",
    # Jaipur
    "जयपुर": "Jaipur",
    # Bengaluru alternative English
    "bangalore": "Bengaluru",
    # Add more as needed...
}

# Also prepare english names list (lowercase) from CSV
ENGLISH_LOCATIONS = [loc.lower() for loc in df["Location"].unique()]

# Year regex (4-digit 19xx/20xx)
year_pattern = re.compile(r'\b(19|20)\d{2}\b')

def extract_year_from_text(text):
    """
    Return int year or None.
    Handles Devanagari digits as well (we convert beforehand).
    """
    try:
        cleaned = convert_devanagari_digits(text)
        m = year_pattern.search(cleaned)
        if m:
            return int(m.group(0))
    except Exception:
        pass
    return None

def map_hindi_to_english_location(text):
    """
    Try to map a mixed (Hindi+English) input to an English location present in dataset.
    Returns exact-cased dataset Location string if found, else None.
    """
    norm = text
    # check Hindi mapping keys first
    for hin_key, eng_val in HINDI_TO_ENG.items():
        if hin_key in norm:
            # find the dataset canonical version (case sensitive)
            matches = df[df["Location"].str.lower() == eng_val.lower()]["Location"].unique()
            if len(matches) > 0:
                return matches[0]
            return eng_val
    # check English names within text
    low = norm.lower()
    for eng in ENGLISH_LOCATIONS:
        if eng in low:
            matches = df[df["Location"].str.lower() == eng]["Location"].unique()
            if len(matches) > 0:
                return matches[0]
            return eng.title()
    return None

# ---------------------------
# Show chat history
# ---------------------------
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# ---------------------------
# Main chat input (no walrus operator)
# ---------------------------
prompt = st.chat_input("Type or speak your question (e.g., 'अंबाला 2022 का स्टेटस' or 'Ambala 2022 status')")

if prompt:
    # record user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Normalize input: keep Hindi characters, convert Devanagari digits to ASCII digits for year extraction
    is_hindi = contains_devanagari(prompt)
    normalized = prompt
    if is_hindi:
        normalized = convert_devanagari_digits(prompt)
    normalized_lower = normalized.lower()

    # extract year if present
    year = extract_year_from_text(normalized)

    # map location
    location = map_hindi_to_english_location(normalized)

    matched_row = None
    forecast_result = None
    chart_buffer = None

    # detect forecast keywords (English + Hindi)
    forecast_keywords = [
        "forecast", "predict", "prediction", "trend", "forecasting",
        "भविष्यवाणी", "अनुमान", "पूर्वानुमान", "अनुमान लगाइए", "अगला", "पुर्वानुमान"
    ]
    wants_forecast = any(k in normalized_lower for k in forecast_keywords)

    # --------------
    # Forecast mode (simple linear projection using last two years)
    # --------------
    try:
        if wants_forecast and location:
            history = df[df["Location"].str.lower() == location.lower()].sort_values("Year")
            if len(history) >= 2:
                last_two = history.tail(2)
                recharge_trend = last_two["Recharge"].iloc[-1] - last_two["Recharge"].iloc[-2]
                extraction_trend = last_two["Extraction"].iloc[-1] - last_two["Extraction"].iloc[-2]

                forecast_year = int(last_two["Year"].iloc[-1]) + 1
                forecast_recharge = round(float(last_two["Recharge"].iloc[-1]) + recharge_trend, 2)
                forecast_extraction = round(float(last_two["Extraction"].iloc[-1]) + extraction_trend, 2)

                forecast_result = {
                    "Location": location,
                    "Year": forecast_year,
                    "Recharge": forecast_recharge,
                    "Extraction": forecast_extraction,
                }

                # build a chart for display
                fig, ax = plt.subplots()
                ax.plot(history["Year"], history["Recharge"], marker="o", label="Recharge (Past)")
                ax.plot(history["Year"], history["Extraction"], marker="o", label="Extraction (Past)")
                ax.plot([forecast_year], [forecast_recharge], "bo", label="Recharge (Forecast)")
                ax.plot([forecast_year], [forecast_extraction], "ro", label="Extraction (Forecast)")
                ax.set_title(f"{location} - Forecast {forecast_year}")
                ax.legend()
                chart_buffer = io.BytesIO()
                fig.savefig(chart_buffer, format="png")
                st.pyplot(fig)
        else:
            # Normal lookup
            if location and year:
                subset = df[(df["Location"].str.lower() == location.lower()) & (df["Year"] == int(year))]
                if not subset.empty:
                    matched_row = subset.iloc[0]
            elif location:
                # no year provided: return latest year record for location
                subset = df[df["Location"].str.lower() == location.lower()].sort_values("Year")
                if not subset.empty:
                    matched_row = subset.iloc[-1]
            else:
                # try to infer any location by scanning english tokens if not found
                for eng in ENGLISH_LOCATIONS:
                    if eng in normalized_lower:
                        subset = df[df["Location"].str.lower() == eng]
                        if not subset.empty:
                            matched_row = subset.iloc[-1]
                            break
    except Exception as e:
        st.error(f"Internal error while searching data: {e}")

    # -------------------------
    # Mock weather info (offline)
    # -------------------------
    weather_context = ""
    if weather_mode:
        temp = random.randint(18, 38)
        rain = random.choice([0, 0, 0, 2, 5, 10])
        weather_context = f" 🌦️ (mock) Temp {temp}°C, Rain {rain} mm."

    # -------------------------
    # Build the answer (offline mock)
    # -------------------------
    if forecast_result:
        answer_en = (f"📈 Forecast for {forecast_result['Location']} in {forecast_result['Year']}: "
                     f"Recharge = {forecast_result['Recharge']} MCM, Extraction = {forecast_result['Extraction']} MCM. "
                     f"Recommend water-saving measures.{weather_context}")
    elif matched_row is not None:
        answer_en = (f"🌍 In {matched_row['Location']} ({matched_row['Year']}): Recharge = {matched_row['Recharge']} MCM, "
                     f"Extraction = {matched_row['Extraction']} MCM, Stage = {matched_row['Stage']}. "
                     f"Status: {matched_row['Category']}.{weather_context}")
    else:
        answer_en = "⚠️ Sorry, I couldn't find exact data for that location/year in the demo dataset. Try another place or year."

    # -------------------------
    # Basic offline English -> Hindi phrase mapping for display (best-effort)
    # -------------------------
    def simple_en_to_hi(text):
        mapping = {
            "Forecast for": "पूर्वानुमान",
            "Recharge": "रीचार्ज",
            "Extraction": "निकासी",
            "Recommend": "सुझाव",
            "Recommend water-saving measures.": "जल संरक्षण के उपाय सुझाएं।",
            "In ": "में ",
            "Status:": "स्थिति:",
            "Sorry, I couldn't find exact data for that location/year in the demo dataset. Try another place or year.": "क्षमा करें, मेरे पास उस स्थान/वर्ष का सही डेटा उपलब्ध नहीं है। कृपया कोई अन्य स्थान/वर्ष आज़माएँ।",
            "MCM": "MCM"
        }
        out = text
        for k, v in mapping.items():
            out = out.replace(k, v)
        return out

    # Choose language for display
    if lang_choice == "Hindi":
        # If user input contains Devanagari, prefer Hindi-style mapping; else still map phrases
        answer = simple_en_to_hi(answer_en)
    else:
        answer = answer_en

    # -------------------------
    # Display assistant message + chart
    # -------------------------
    with st.chat_message("assistant"):
        st.markdown(answer)
        if matched_row is not None:
            fig, ax = plt.subplots()
            ax.bar(["Recharge", "Extraction"], [matched_row["Recharge"], matched_row["Extraction"]],
                   color=["#00b4d8", "#ff6b6b"])
            ax.set_title(f"{matched_row['Location']} - {matched_row['Year']}")
            st.pyplot(fig)
        elif chart_buffer is not None:
            # show forecast chart (we already showed it earlier but ensure visible)
            try:
                chart_buffer.seek(0)
                st.image(chart_buffer)
            except:
                pass

    # -------------------------
    # Voice output (TTS)
    # -------------------------
    if voice_output:
        try:
            tts_lang = "hi" if lang_choice == "Hindi" else "en"
            tts = gTTS(text=answer, lang=tts_lang)
            tts_file = "answer_tts.mp3"
            tts.save(tts_file)
            with open(tts_file, "rb") as f:
                audio_bytes = f.read()
                st.audio(audio_bytes, format="audio/mp3")
            # optional: remove temp file
            try:
                os.remove(tts_file)
            except:
                pass
        except Exception as e:
            st.warning("Voice output failed (gTTS error or missing dependency). Continuing without voice.")

    # -------------------------
    # Save report state
    # -------------------------
    st.session_state.messages.append({"role": "assistant", "content": answer})
    st.session_state.latest_report = {"question": prompt, "answer": answer, "chart": chart_buffer, "row": matched_row or forecast_result}

# -------------------------
# Dashboard mode
# -------------------------
if dashboard_mode:
    st.subheader("📊 Groundwater Category Distribution (demo)")
    summary = df.groupby("Category").size()
    st.bar_chart(summary)

# -------------------------
# Report download (PDF)
# -------------------------
if st.session_state.latest_report:
    if st.button("📥 Download Report (PDF)"):
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Arial", size=12)
        pdf.multi_cell(0, 8, f"AquaSarthi Report\n\nQ: {st.session_state.latest_report['question']}\n\nA: {st.session_state.latest_report['answer']}")
        # include chart if available: write temp png and embed
        chart = st.session_state.latest_report.get("chart")
        if chart:
            try:
                chart.seek(0)
                with open("temp_chart.png", "wb") as f:
                    f.write(chart.read())
                pdf.image("temp_chart.png", x=10, w=180)
                try:
                    os.remove("temp_chart.png")
                except:
                    pass
            except Exception:
                pass
        out_path = "aquasarthi_report.pdf"
        pdf.output(out_path)
        with open(out_path, "rb") as f:
            st.download_button("Download PDF", data=f.read(), file_name=out_path, mime="application/pdf")
