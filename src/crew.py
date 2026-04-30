"""
CrewAI Orchestration — Agentic Dev Team
Manages the 3-agent pipeline: Analyst → Developer → QA
With full real-time logging via step_callback and task_callback.
"""

import os
import sys
import io
import logging
import yaml
from pathlib import Path
from datetime import datetime
from crewai import Agent, Task, Crew, Process, LLM
from crewai_tools import FileWriterTool, FileReadTool, DirectoryReadTool
from dotenv import load_dotenv

from .tools.project_tools import ProjectScaffoldTool, CommandRunnerTool

load_dotenv()

# Configure logging to also be capturable
logger = logging.getLogger("agentic")
logger.setLevel(logging.DEBUG)


# ─── LLM Configuration ───────────────────────────────────────────────
def get_llm(model: str = None, api_key: str = None, api_base: str = None):
    """
    Initialize LLM via litellm.

    Supports two modes:
    - Gemini (default): model="gemini/gemini-2.0-flash", requires GEMINI_API_KEY
    - OpenAI-compatible: model="<model-name>", api_base="https://..."
      The model will be prefixed with 'hosted_vllm/' automatically for litellm routing
      (native CrewAI provider — no extra litellm install required).
    """
    # ── OpenAI-compatible custom endpoint ──
    if api_base:
        api_base = api_base.rstrip("/")
        model = model or "model"
        # Ensure litellm routes via hosted_vllm (native OpenAI-compatible, no litellm pkg needed)
        if not model.startswith("hosted_vllm/"):
            model = model.removeprefix("openai/")  # strip stale openai/ prefix if present
            model = f"hosted_vllm/{model}"
        # Custom/tunneled endpoints may not require auth; use "EMPTY" as dummy key
        api_key = api_key or "EMPTY"
        # Mimic a browser User-Agent to bypass Cloudflare WAF bot protection.
        # Python's default httpx/requests UA (e.g. "python-httpx/0.x") gets blocked.
        return LLM(
            model=model,
            api_key=api_key,
            base_url=api_base,
            extra_headers={
                "User-Agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json",
            },
        )

    # ── Gemini (default) ──
    model = model or "gemini/gemini-2.0-flash"
    api_key = api_key or os.environ.get("GEMINI_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY not found! Please provide it in the configuration.")

    return LLM(
        model=model,
        api_key=api_key,
    )


# ─── Config Loader ───────────────────────────────────────────────────
def load_config(filename: str) -> dict:
    """Load YAML config from src/config/ directory."""
    config_dir = Path(__file__).parent / "config"
    with open(config_dir / filename, "r") as f:
        return yaml.safe_load(f)


class AgenticDevCrew:
    """
    Orchestrates the multi-agent development pipeline.

    Workflow:
    1. Business Analyst → Produces tech spec (SPEC.md)
    2. Fullstack Developer → Builds the application
    3. QA Engineer → Tests and reviews

    Modes:
    - CLI mode (human_input=True): User approves at each phase via terminal
    - Web mode (human_input=False): Runs autonomously with WebSocket updates
    """

    def __init__(self, output_dir: str = "output", callback=None, web_mode: bool = False, model: str = None, api_key: str = None, api_base: str = None):
        self.output_dir = os.path.abspath(output_dir)
        self.callback = callback
        self.web_mode = web_mode
        self.llm = get_llm(model=model, api_key=api_key, api_base=api_base)
        self._current_task_index = 0
        self._task_names = ["analysis", "development", "qa"]
        self._task_labels = [
            "🔍 Business Analyst — Requirements Analysis",
            "💻 Fullstack Developer — Application Development",
            "🧪 QA Engineer — Quality Assurance",
        ]

        # Ensure output directory exists
        os.makedirs(self.output_dir, exist_ok=True)

        # Load configs
        self.agents_config = load_config("agents.yaml")
        self.tasks_config = load_config("tasks.yaml")

        # Initialize tools
        self.file_writer = FileWriterTool()
        self.file_reader = FileReadTool()
        self.dir_reader = DirectoryReadTool()
        self.scaffold_tool = ProjectScaffoldTool()
        self.command_runner = CommandRunnerTool()

    def _notify(self, event_type: str, data: dict):
        """Send progress update via callback."""
        if self.callback:
            try:
                self.callback(event_type, data)
            except Exception as e:
                print(f"[callback error] {e}")

    # ─── CrewAI Callbacks ─────────────────────────────────────────────
    def _on_step(self, step_output):
        """
        Called after EVERY agent step (tool call, thinking, etc).
        This is the key to real-time logging.
        """
        try:
            step_type = type(step_output).__name__

            if step_type == "AgentFinish":
                # Agent finished its current task
                output_text = str(getattr(step_output, 'output', '') or getattr(step_output, 'return_values', ''))
                # Truncate long output for log
                display = output_text[:300] + "..." if len(output_text) > 300 else output_text
                self._notify("agent_log", {
                    "message": f"✅ Agent finished thinking. Output preview: {display}",
                    "log_type": "success",
                })
            elif step_type == "AgentAction":
                # Agent is using a tool
                tool = getattr(step_output, 'tool', 'unknown')
                tool_input = str(getattr(step_output, 'tool_input', ''))
                display_input = tool_input[:200] + "..." if len(tool_input) > 200 else tool_input
                self._notify("agent_log", {
                    "message": f"🔧 Using tool: {tool}",
                    "log_type": "tool",
                })
                if display_input:
                    self._notify("agent_log", {
                        "message": f"   ↳ Input: {display_input}",
                        "log_type": "tool",
                    })
            elif step_type == "ToolResult":
                result_text = str(getattr(step_output, 'result', ''))
                display = result_text[:200] + "..." if len(result_text) > 200 else result_text
                self._notify("agent_log", {
                    "message": f"   ↳ Tool result: {display}",
                    "log_type": "tool",
                })
            else:
                # Generic step
                text = str(step_output)
                if text and len(text.strip()) > 0:
                    display = text[:300] + "..." if len(text) > 300 else text
                    self._notify("agent_log", {
                        "message": f"📋 Step ({step_type}): {display}",
                        "log_type": "system",
                    })
        except Exception as e:
            self._notify("agent_log", {
                "message": f"⚠️ Step callback error: {str(e)}",
                "log_type": "error",
            })

        # --- Token Tracking ---
        try:
            # Check for token usage in step_output
            usage = getattr(step_output, 'usage_metrics', None)
            if usage:
                self._notify("token_usage", {
                    "total_tokens": usage.get("total_tokens", 0),
                    "prompt_tokens": usage.get("prompt_tokens", 0),
                    "completion_tokens": usage.get("completion_tokens", 0),
                })
        except:
            pass

        # Check for Quota/Rate Limit Errors in output string
        output_str = str(step_output).lower()
        if any(k in output_str for k in ["quota exceeded", "rate limit", "429", "resource exhausted"]):
            self._notify("token_error", {
                "message": "🚨 API Quota Exceeded or Rate Limit Reached!",
                "detail": output_str[:200]
            })

    def _on_task_complete(self, task_output):
        """
        Called when a task completes.
        Updates phase status in the pipeline progress bar.
        """
        try:
            task_desc = str(getattr(task_output, 'description', ''))[:100]
            raw_output = str(getattr(task_output, 'raw', ''))
            output_preview = raw_output[:500] + "..." if len(raw_output) > 500 else raw_output

            # Determine which phase just completed
            phase = self._task_names[self._current_task_index] if self._current_task_index < len(self._task_names) else "unknown"
            phase_label = self._task_labels[self._current_task_index] if self._current_task_index < len(self._task_labels) else "Unknown"

            self._notify("agent_log", {
                "message": f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
                "log_type": "system",
            })
            self._notify("agent_log", {
                "message": f"✅ TASK COMPLETE: {phase_label}",
                "log_type": "success",
            })
            self._notify("agent_log", {
                "message": f"📄 Output preview: {output_preview}",
                "log_type": "system",
            })
            self._notify("agent_log", {
                "message": f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
                "log_type": "system",
            })

            # Notify phase completion
            self._notify("phase_complete", {
                "phase": phase,
                "message": f"Phase {phase} completed",
            })

            # Move to next phase
            self._current_task_index += 1

            # Notify next phase start
            if self._current_task_index < len(self._task_names):
                next_phase = self._task_names[self._current_task_index]
                next_label = self._task_labels[self._current_task_index]
                self._notify("phase_start", {
                    "phase": next_phase,
                    "message": f"Starting: {next_label}",
                })
                self._notify("agent_log", {
                    "message": f"🚀 Starting: {next_label}",
                    "log_type": "agent",
                })

        except Exception as e:
            self._notify("agent_log", {
                "message": f"⚠️ Task callback error: {str(e)}",
                "log_type": "error",
            })

    # ─── Agent Factory ────────────────────────────────────────────────
    def _create_analyst(self) -> Agent:
        config = self.agents_config["business_analyst"]
        return Agent(
            role=config["role"].strip(),
            goal=config["goal"].strip(),
            backstory=config["backstory"].strip(),
            verbose=config.get("verbose", True),
            allow_delegation=config.get("allow_delegation", False),
            llm=self.llm,
            tools=[self.file_writer, self.dir_reader],
            step_callback=self._on_step,
        )

    def _create_developer(self) -> Agent:
        config = self.agents_config["fullstack_developer"]
        return Agent(
            role=config["role"].strip(),
            goal=config["goal"].strip(),
            backstory=config["backstory"].strip(),
            verbose=config.get("verbose", True),
            allow_delegation=config.get("allow_delegation", False),
            llm=self.llm,
            tools=[
                self.file_writer,
                self.file_reader,
                self.dir_reader,
                self.scaffold_tool,
                self.command_runner,
            ],
            step_callback=self._on_step,
        )

    def _create_qa(self) -> Agent:
        config = self.agents_config["qa_engineer"]
        return Agent(
            role=config["role"].strip(),
            goal=config["goal"].strip(),
            backstory=config["backstory"].strip(),
            verbose=config.get("verbose", True),
            allow_delegation=config.get("allow_delegation", False),
            llm=self.llm,
            tools=[
                self.file_reader,
                self.dir_reader,
                self.command_runner,
            ],
            step_callback=self._on_step,
        )

    # ─── Task Factory ─────────────────────────────────────────────────
    def _create_tasks(self, user_input: str, agents: dict) -> list[Task]:
        tc = self.tasks_config

        # In web mode, disable human_input (no stdin available)
        use_human_input = not self.web_mode

        # Task 1: Requirements Analysis
        analysis_task = Task(
            description=tc["requirements_analysis"]["description"].format(
                user_input=user_input
            ),
            expected_output=tc["requirements_analysis"]["expected_output"],
            agent=agents["analyst"],
            human_input=use_human_input,
            output_file=os.path.join(self.output_dir, "SPEC.md"),
        )

        # Task 2: Application Development
        dev_task = Task(
            description=tc["application_development"]["description"].format(
                output_dir=self.output_dir,
                spec_content="{Read from SPEC.md output of previous task}",
            ),
            expected_output=tc["application_development"]["expected_output"],
            agent=agents["developer"],
            human_input=use_human_input,
            context=[analysis_task],
        )

        # Task 3: Quality Assurance
        qa_task = Task(
            description=tc["quality_assurance"]["description"].format(
                output_dir=self.output_dir,
            ),
            expected_output=tc["quality_assurance"]["expected_output"],
            agent=agents["qa"],
            human_input=use_human_input,
            context=[analysis_task, dev_task],
            output_file=os.path.join(self.output_dir, "QA_REPORT.md"),
        )

        return [analysis_task, dev_task, qa_task]

    # ─── Run Pipeline ─────────────────────────────────────────────────
    def run(self, user_input: str) -> str:
        """
        Execute the full development pipeline.
        """
        self._current_task_index = 0

        self._notify("pipeline_start", {
            "message": "🚀 Starting Agentic Dev Team pipeline...",
            "user_input": user_input,
            "output_dir": self.output_dir,
        })

        # Create agents
        try:
            self._notify("agent_log", {
                "message": f"🔧 Initializing AI agents with {getattr(self.llm, 'model', 'Gemini')}...",
                "log_type": "system",
            })

            agents = {
                "analyst": self._create_analyst(),
                "developer": self._create_developer(),
                "qa": self._create_qa(),
            }
        except Exception as e:
            self._notify("pipeline_error", {
                "message": f"❌ Failed to create agents: {str(e)}",
            })
            raise

        self._notify("agents_ready", {
            "message": "🤖 All 3 agents initialized and ready",
            "agents": ["Business Analyst", "Fullstack Developer", "QA Engineer"],
        })

        self._notify("agent_log", {
            "message": "👤 Agent 1: Senior Business Analyst & System Architect",
            "log_type": "agent",
        })
        self._notify("agent_log", {
            "message": "👤 Agent 2: Senior Fullstack Developer",
            "log_type": "agent",
        })
        self._notify("agent_log", {
            "message": "👤 Agent 3: Senior QA Engineer & Code Reviewer",
            "log_type": "agent",
        })

        # Create tasks
        tasks = self._create_tasks(user_input, agents)

        self._notify("agent_log", {
            "message": f"📂 Output directory: {self.output_dir}",
            "log_type": "system",
        })
        self._notify("agent_log", {
            "message": f"📝 User request: {user_input[:200]}{'...' if len(user_input) > 200 else ''}",
            "log_type": "system",
        })

        # Phase 1 start
        self._notify("phase_start", {
            "phase": "analysis",
            "message": "Starting Phase 1: Requirements Analysis",
        })
        self._notify("agent_log", {
            "message": "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "log_type": "system",
        })
        self._notify("agent_log", {
            "message": "🚀 PHASE 1: Business Analyst starting requirements analysis...",
            "log_type": "agent",
        })
        self._notify("agent_log", {
            "message": "   Analyzing user requirements...",
            "log_type": "system",
        })
        self._notify("agent_log", {
            "message": "   Designing tech stack, database schema, API endpoints...",
            "log_type": "system",
        })
        self._notify("agent_log", {
            "message": "   ⏳ This may take 30-60 seconds per phase...",
            "log_type": "system",
        })
        self._notify("agent_log", {
            "message": "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "log_type": "system",
        })

        # Assemble crew with callbacks
        crew = Crew(
            agents=list(agents.values()),
            tasks=tasks,
            process=Process.sequential,
            verbose=True,
            task_callback=self._on_task_complete,
            output_log_file=os.path.join(self.output_dir, "crew_log.txt"),
        )

        self._notify("crew_start", {
            "message": "⚡ Crew assembled. Executing sequential pipeline...",
        })

        # Execute
        try:
            result = crew.kickoff()
            
            # Send final usage metrics
            final_usage = getattr(crew, 'usage_metrics', None)
            if final_usage:
                self._notify("token_usage", {
                    "total_tokens": final_usage.total_tokens,
                    "prompt_tokens": final_usage.prompt_tokens,
                    "completion_tokens": final_usage.completion_tokens,
                    "successful_requests": final_usage.successful_requests,
                    "is_final": True
                })
                self._notify("agent_log", {
                    "message": f"📊 Final Usage: {final_usage.total_tokens} tokens ({final_usage.prompt_tokens} prompt, {final_usage.completion_tokens} completion)",
                    "log_type": "system",
                })
        except Exception as e:
            import traceback
            error_msg = str(e).lower()
            if any(k in error_msg for k in ["quota", "exhausted", "rate limit", "429"]):
                self._notify("token_error", {
                    "message": "🚨 API Quota Exceeded!",
                    "detail": str(e)
                })
            self._notify("agent_log", {
                "message": f"❌ Error during execution: {str(e)}",
                "log_type": "error",
            })
            self._notify("agent_log", {
                "message": traceback.format_exc(),
                "log_type": "error",
            })
            self._notify("pipeline_error", {
                "message": f"❌ Pipeline failed: {str(e)}",
            })
            raise

        self._notify("agent_log", {
            "message": "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "log_type": "system",
        })
        self._notify("agent_log", {
            "message": "🎉 ALL PHASES COMPLETE! Your application has been generated.",
            "log_type": "success",
        })
        self._notify("agent_log", {
            "message": f"📂 Files saved to: {self.output_dir}",
            "log_type": "success",
        })
        self._notify("agent_log", {
            "message": "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "log_type": "system",
        })

        self._notify("pipeline_complete", {
            "message": "🎉 Pipeline complete!",
            "output_dir": self.output_dir,
        })

        return result
