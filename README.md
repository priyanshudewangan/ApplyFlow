# ⚡️ ApplyFlow AI

ApplyFlow AI is an intelligent, automated internship application bot designed to find matching internships and automatically apply to them. It features a modern Streamlit dashboard and a terminal interface to streamline your job search on platforms like Internshala and LinkedIn.

## 🚀 Features

- **Automated Applications:** Automatically search for and apply to internships on Internshala and LinkedIn using Playwright.
- **Smart Resume Parsing:** Upload your PDF resume, and ApplyFlow uses Gemini AI to extract, structure, and save your timeline locally (`profile.json`) for precise application auto-filling.
- **AI-Powered Form Filling:** Leverages Google's Gemini AI to intelligently answer custom application questions based on your profile.
- **Startup Sourcing & Lead Generation:** Extract startup information and HR contacts without applying automatically. Use the built-in cold DM/Email templates to reach out to founders and HR directly!
- **Smart Filtering:** Apply specific filters to target "Latest Internships," "Startups," "Paid (Stipend)," and jobs with "<10 Applicants."
- **Local Analytics Dashboard:** View application success rates, detailed pipeline analytics, and application histories without your data ever leaving your machine.

## 🛠 Prerequisites

Make sure you have the following installed:
- Python 3.9+
- [Playwright](https://playwright.dev/python/docs/intro) dependencies

## 📦 Installation & Setup

1. **Clone the repository (or navigate to your directory):**
   ```bash
   cd internship-autofill
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   playwright install
   ```

3. **Set up your Environment Variables:**
   A `.env` file will be created automatically when you run the Streamlit app. You can configure your credentials from the Dashboard UI under "Setup & Resume" or manually add them to your `.env` file:
   ```env
   GEMINI_API_KEY=your_gemini_api_key
   LINKEDIN_EMAIL=your_linkedin_email
   LINKEDIN_PASSWORD=your_linkedin_password
   INTERNSHALA_EMAIL=your_internshala_email
   INTERNSHALA_PASSWORD=your_internshala_password
   ```

## 🎮 Usage

You can run ApplyFlow AI through the web interface (recommended) or the command line.

### Option 1: Web Interface (Streamlit Dashboard)
Launch the beautiful user interface to manage settings, view stats, and run bots.
```bash
streamlit run app.py
```
**Steps within the Dashboard:**
1. Go to **"⚙️ Setup & Resume"** to add your API keys and login credentials.
2. Upload your PDF resume in the same tab to parse your profile.
3. Go to **"🤖 Run Bots"** to enable filters and launch the Internshala or LinkedIn bot.

### Option 2: Command Line Interface (CLI)
Run the script directly via the terminal.
```bash
python main.py
```
The CLI provides options to:
1. Run the Internshala Bot
2. Run the LinkedIn Bot
3. Parse your Resume (generates `profile.json`)
4. View Application Stats

## ⚙️ Configuration (`config.yaml`)

You can modify internal bot behaviors like application caps, delay timers (to mimic human behavior), LLM settings, and stealth browser configurations by editing the `config.yaml` file.

- **Search Settings:** Max applications per run, keywords, etc.
- **Delay Settings:** Human-like typing, page loading, and clicking delays.
- **Stealth Settings:** Headless modes, Viewports, User Agents.

## ⚠️ Important Notes

- **LinkedIn Risk:** The LinkedIn bot runs with a high anti-bot detection risk. You may need to manually solve CAPTCHAs in the spawned browser window. Headless mode for LinkedIn is generally discouraged.
- **Privacy First:** Your credentials and your generated `profile.json` stay locally on your machine.
- **Rate Limits:** Keep an eye on Gemini AI API rate limits if the resume parser or form filler starts failing.

## 📄 License

ApplyFlow AI - Built to give you the advantage in your internship hunt. Use responsibly!
