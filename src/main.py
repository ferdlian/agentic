"""
CLI Entry Point for Agentic Dev Team.
Usage: python -m src.main "Saya ingin buat aplikasi ..."
"""

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.crew import AgenticDevCrew


def main():
    """Run the agentic dev team from command line."""
    if len(sys.argv) < 2:
        print("""
╔══════════════════════════════════════════════════════════════╗
║                   🤖 AGENTIC DEV TEAM                       ║
║                                                              ║
║   Multi-Agent Software Development System                    ║
║   Analyst → Developer → QA                                   ║
║                                                              ║
║   Usage:                                                     ║
║     python -m src.main "Deskripsi aplikasi Anda"             ║
║                                                              ║
║   Example:                                                   ║
║     python -m src.main "Buatkan aplikasi todo list           ║
║     dengan Node.js, Express, dan MongoDB"                    ║
║                                                              ║
║   Web UI:                                                    ║
║     python -m src.server                                     ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
        """)
        sys.exit(1)

    user_input = " ".join(sys.argv[1:])

    print(f"""
╔══════════════════════════════════════════════════════════════╗
║                   🤖 AGENTIC DEV TEAM                       ║
╚══════════════════════════════════════════════════════════════╝

📝 Your request:
{user_input}

📂 Output directory: ./output/

🔄 Starting pipeline...
    """)

    def cli_callback(event_type, data):
        """Print progress to CLI."""
        msg = data.get("message", "")
        print(f"\n{'─'*60}")
        print(f"  [{event_type}] {msg}")
        print(f"{'─'*60}\n")

    crew = AgenticDevCrew(output_dir="output", callback=cli_callback)
    result = crew.run(user_input)

    print(f"""
╔══════════════════════════════════════════════════════════════╗
║                   ✅ PIPELINE COMPLETE                       ║
╚══════════════════════════════════════════════════════════════╝

📂 Generated files are in: ./output/
📋 Specification: ./output/SPEC.md
🧪 QA Report: ./output/QA_REPORT.md

Result:
{result}
    """)


if __name__ == "__main__":
    main()
