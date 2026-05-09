import streamlit as st
import asyncio
import os
import json
import sqlite3
import pandas as pd
from dotenv import load_dotenv, set_key

# --- PAGE CONFIG ---
st.set_page_config(page_title="ApplyFlow AI", page_icon="⚡️", layout="wide", initial_sidebar_state="expanded")

# --- CUSTOM CSS ---
st.markdown("""
<style>
    /* Hide top header and footer for an app-like feel */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    /* Sleek card styling */
    div.stMetric {
        background-color: #1E293B;
        padding: 20px;
        border-radius: 12px;
        border: 1px solid #334155;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
        text-align: center;
    }
    
    /* Improve button aesthetics */
    .stButton>button {
        border-radius: 8px;
        transition: all 0.2s ease;
        font-weight: 600;
        width: 100%;
        border: none;
    }
    .stButton>button[kind="primary"] {
        background: linear-gradient(135deg, #FACC15 0%, #EAB308 100%);
        color: #0F172A;
    }
    .stButton>button[kind="primary"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 12px rgba(250, 204, 21, 0.4);
        background: linear-gradient(135deg, #FDE047 0%, #FACC15 100%);
        color: #0F172A;
    }
</style>
""", unsafe_allow_html=True)

# Ensure environment
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")
if not os.path.exists(ENV_PATH):
    open(ENV_PATH, 'a').close()

load_dotenv(ENV_PATH)

from bots.internshala_bot import InternshalaBot
from bots.linkedin_bot import LinkedInBot
from utils import database

# Helper func to run async
def run_async(coro):
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)

def load_stats():
    run_async(database.init())
    total = run_async(database.get_total_applied())
    internshala = run_async(database.get_stats("internshala"))
    linkedin = run_async(database.get_stats("linkedin"))
    return total, internshala, linkedin

# --- SIDEBAR ---
with st.sidebar:
    st.image("https://upload.wikimedia.org/wikipedia/commons/e/e9/Linkedin_icon.svg", width=50) # Fallback logo
    st.title("⚡️ ApplyFlow AI")
    st.markdown("Automate your internship applications with AI.")
    st.divider()
    page = st.radio("Navigation", ["📊 Dashboard", "🎯 Sourced Leads", "⚙️ Setup & Resume", "🤖 Run Bots"], label_visibility="collapsed")
    st.divider()
    st.caption("© 2026 ApplyFlow v2.0")

# --- ROUTER ---
if page == "📊 Dashboard":
    st.title("Welcome back! 👋")
    st.markdown("Here is the live status of your automated job applications.")
    
    total, internshala, linkedin = load_stats()
    
    # Hero Metric Card
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.metric("Total Successful Applications 🎉", total)
    
    st.divider()
    
    # Detailed Stats tabs
    t1, t2 = st.tabs(["Internshala Pipeline", "LinkedIn Pipeline"])
    with t1:
        st.json(internshala)
    with t2:
        st.json(linkedin)

    st.markdown("### 📝 Recent Applications")
    db_path = os.path.join(BASE_DIR, "data", "applications.db")
    if os.path.exists(db_path):
        conn = sqlite3.connect(db_path)
        df = pd.read_sql_query("SELECT platform, url, job_title, company, status, updated_at FROM applications ORDER BY id DESC LIMIT 50", conn)
        st.dataframe(df, use_container_width=True, hide_index=True)
        conn.close()

elif page == "🎯 Sourced Leads":
    st.title("🎯 Sourced Startup Leads")
    st.markdown("Instead of automatically applying, use the bot to extract startups and reach out to them directly. This generally yields a 10x higher response rate.")
    
    run_async(database.init())
    leads = run_async(database.get_recent_leads(100))
    
    if leads:
        df_leads = pd.DataFrame(leads)
        
        # Display the data
        st.dataframe(
            df_leads,
            use_container_width=True,
            hide_index=True,
            column_config={
                "url": st.column_config.LinkColumn("Job Link"),
                "contact_info": st.column_config.TextColumn("HR / Contact Info"),
            }
        )
        
        st.divider()
        st.markdown("### 📧 Cold DM Template")
        st.info("Copy this template and send it via LinkedIn DM or Email to the founder/HR.")
        
        selected_lead = st.selectbox("Select a lead to generate template", df_leads['company'].tolist())
        if selected_lead:
            lead_row = df_leads[df_leads['company'] == selected_lead].iloc[0]
            template = f"""Hi there,

I recently came across the {lead_row['job_title']} position at {lead_row['company']}. I'm a developer with hands-on experience in React, Node.js, and Machine Learning. 

I recently built an automated computer vision system using OpenCV and deployed it on AWS. I don't just study AI—I ship products. 
My portfolio: priyanshu-s-portfolio3.vercel.app

I'd love to chat and see if I can help {lead_row['company']} move faster. Let me know if you have 5 minutes!

Best,
Priyanshu"""
            st.code(template, language="text")
    else:
        st.info("No leads sourced yet. Go to 'Run Bots' and enable 'Extract Leads Only' to start gathering startups!")

elif page == "⚙️ Setup & Resume":
    st.title("⚙️ Engine Configuration")
    
    st.markdown("### 1. API Keys & Credentials")
    with st.expander("Update Credentials", expanded=True):
        st.markdown("Your passwords are saved **locally** and never sent to a cloud server.")
        with st.form("api_keys"):
            gemini_key = st.text_input("Gemini API Key 🔑", type="password", value=os.getenv("GEMINI_API_KEY", ""))
            
            c1, c2 = st.columns(2)
            with c1:
                in_email = st.text_input("LinkedIn Email", value=os.getenv("LINKEDIN_EMAIL", ""))
                in_pass = st.text_input("LinkedIn Password", type="password", value=os.getenv("LINKEDIN_PASSWORD", ""))
            with c2:
                ish_email = st.text_input("Internshala Email", value=os.getenv("INTERNSHALA_EMAIL", ""))
                ish_pass = st.text_input("Internshala Password", type="password", value=os.getenv("INTERNSHALA_PASSWORD", ""))
            
            if st.form_submit_button("Save Credentials", type="primary"):
                set_key(ENV_PATH, "GEMINI_API_KEY", gemini_key)
                set_key(ENV_PATH, "LINKEDIN_EMAIL", in_email)
                set_key(ENV_PATH, "LINKEDIN_PASSWORD", in_pass)
                set_key(ENV_PATH, "INTERNSHALA_EMAIL", ish_email)
                set_key(ENV_PATH, "INTERNSHALA_PASSWORD", ish_pass)
                st.success("Credentials saved seamlessly.")

    st.markdown("### 2. Smart Resume Parsing")
    st.info("Upload your PDF resume below. Gemini will extract, structure, and save your timeline to `profile.json`.")
    uploaded_file = st.file_uploader("Drop your PDF here", type="pdf")
    
    if uploaded_file is not None:
        if st.button("Extract Data with AI ✨", type="primary"):
            data_dir = os.path.join(BASE_DIR, "data")
            os.makedirs(data_dir, exist_ok=True)
            pdf_path = os.path.join(data_dir, "temp_resume.pdf")
            with open(pdf_path, "wb") as f:
                f.write(uploaded_file.getbuffer())
            
            from utils import resume_parser, llm_helper
            with st.spinner("Analyzing resume topography..."):
                try:
                    profile = run_async(resume_parser.parse_resume_to_profile(pdf_path, llm_helper.generate_raw))
                    if profile:
                        run_async(resume_parser.save_profile(profile))
                        st.balloons()
                        st.success("Profile parsed and saved!")
                        with st.expander("View Generated Profile"):
                            st.json(profile)
                    else:
                        st.error("Operation failed. Gemini might be rate limited.")
                except Exception as e:
                    st.error(f"Analysis error: {e}")

elif page == "🤖 Run Bots":
    st.title("🤖 Mission Control")
    
    profile_path = os.path.join(BASE_DIR, "data", "profile.json")
    if not os.path.exists(profile_path):
        st.error("⚠️ HALT: You need to parse your Resume in Setup first!")
        st.stop()
        
    st.markdown("Select a target platform to commence automated dispatch.")
    
    st.markdown("### 🎯 Smart Filters & Sourcing")
    use_strict_filter = st.toggle(
        "Enable Startup & Stipend Filter", 
        value=True, 
        help="Only applies to Latest Internships, Startups, Paid (Stipend), and <10 Applicants."
    )
    extract_leads_only = st.toggle(
        "Extract Leads Only (Do NOT Apply)",
        value=False,
        help="Instead of applying automatically, the bot will extract the startup's info and HR contact so you can send a Cold Email/DM."
    )
    st.divider()
    
    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True):
            st.markdown("### 💼 Internshala")
            st.markdown("High Success Rate. Usually runs silently in the background without bot detection triggers.")
            if st.button("Launch Internshala Bot", use_container_width=True, type="primary"):
                st.toast("Booting Internshala sequences...")
                try:
                    bot = InternshalaBot()
                    bot.human_review = False 
                    bot.strict_startup_filter = use_strict_filter
                    bot.extract_leads_only = extract_leads_only
                    run_async(bot.run())
                    st.toast("Internshala block completed!")
                except Exception as e:
                    st.error(f"Error: {e}")

    with col2:
        with st.container(border=True):
            st.markdown("### 🔵 LinkedIn")
            st.markdown("High Anti-Bot Risk. May require you to manually solve CAPTCHAs in the pop-up browser.")
            if st.button("Launch LinkedIn Bot", use_container_width=True, type="primary"):
                st.toast("Booting LinkedIn sequences...")
                try:
                    bot = LinkedInBot()
                    bot.human_review = False 
                    bot.strict_startup_filter = use_strict_filter
                    bot.extract_leads_only = extract_leads_only
                    run_async(bot.run())
                    st.toast("LinkedIn block completed!")
                except Exception as e:
                    st.error(f"Error: {e}")
