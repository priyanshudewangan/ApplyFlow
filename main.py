import sys
import os
import asyncio
from aioconsole import ainput

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from bots import internshala_bot, linkedin_bot
from utils.logger import get_logger
from utils import database

log = get_logger("main")

def validate_profile():
    from utils import knowledge_base  # lazy import — avoids chromadb at startup
    profile = knowledge_base.get_profile()
    if not profile:
        log.error("❌ ERROR: data/profile.json not found or empty.")
        log.info("Please create it or run 'Parse Resume' first.")
        sys.exit(1)
        
    personal = profile.get("personal", {})
    if "YOUR_" in str(personal.get("name", "")):
        log.error("❌ ERROR: Your profile.json contains placeholder values.")
        log.info("Please update data/profile.json with your real information before running.")
        sys.exit(1)

async def view_stats():
    """View application statistics."""
    await database.init()
    log.info("\n╔══════════════════════════════════╗")
    log.info("║      Overall Applications        ║")
    log.info("╠══════════════════════════════════╣")
    
    total = await database.get_total_applied()
    log.info(f"║  Total Successful: {total:<14}║")
    
    log.info("║                                  ║")
    log.info("║  Internshala:                    ║")
    i_stats = await database.get_stats("internshala")
    for k, v in i_stats.items():
        log.info(f"║    - {k.capitalize()}: {v:<20}║")

    log.info("║                                  ║")
    log.info("║  LinkedIn:                       ║")
    l_stats = await database.get_stats("linkedin")
    for k, v in l_stats.items():
        log.info(f"║    - {k.capitalize()}: {v:<20}║")
        
    log.info("╚══════════════════════════════════╝")

async def main():
    await database.init()
    
    while True:
        log.info("\n--- Welcome to Internship Autofill v2.0 ---")
        log.info("1. Internshala Bot (High Success Rate)")
        log.info("2. LinkedIn Bot (High Anti-Bot Risk)")
        log.info("3. Parse Resume (Generate profile.json)")
        log.info("4. View Application Stats")
        log.info("5. Exit")
        
        try:
            choice = (await ainput("\nEnter your choice: ")).strip()
        except EOFError:
            break
            
        if choice == '1':
            validate_profile()
            log.info("🚀 Starting Internshala automation...")
            await internshala_bot.main()
        elif choice == '2':
            validate_profile()
            log.info("🚀 Starting LinkedIn automation...")
            await linkedin_bot.main()
        elif choice == '3':
            log.info("📄 Starting Resume Parser...")
            try:
                from utils import llm_helper, resume_parser  # lazy imports
                await resume_parser.run_resume_parser(llm_helper.generate_raw)
            except Exception as e:
                log.error(f"❌ Resume parsing failed: {e}")
        elif choice == '4':
            await view_stats()
        elif choice == '5':
            log.info("Exiting...")
            break
        else:
            if choice:
                log.warning(f"❌ Invalid choice: '{choice}'")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Exiting...")
