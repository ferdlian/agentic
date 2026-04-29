"""
Custom tools for the Agentic Dev Team.
Provides file system operations and command execution for agents.
"""

import os
import subprocess
from typing import Type, ClassVar
from crewai.tools import BaseTool
from pydantic import BaseModel, Field


class ProjectScaffoldInput(BaseModel):
    """Input schema for ProjectScaffoldTool."""
    project_name: str = Field(..., description="Name of the project directory to create")
    structure: str = Field(
        ...,
        description="Directory structure as a newline-separated list of paths. "
                    "Use '/' for directories. Example: 'src/components/\nsrc/pages/\npublic/'"
    )
    base_dir: str = Field(
        default="output",
        description="Base directory where the project will be created"
    )


class ProjectScaffoldTool(BaseTool):
    """Creates a project directory structure from a specification."""
    name: str = "project_scaffold"
    description: str = (
        "Creates a project directory structure. Provide the project name and "
        "a list of directories/files to create. Use this FIRST before writing any code files."
    )
    args_schema: Type[BaseModel] = ProjectScaffoldInput

    def _run(self, project_name: str, structure: str, base_dir: str = "output") -> str:
        root = os.path.abspath(os.path.join(base_dir, project_name))
        created = []

        for path in structure.strip().split("\n"):
            path = path.strip()
            if not path:
                continue

            full_path = os.path.join(root, path)

            # If path ends with / or has no extension, treat as directory
            if path.endswith("/") or "." not in os.path.basename(path):
                os.makedirs(full_path, exist_ok=True)
                created.append(f"📁 {path}")
            else:
                # It's a file — create parent dirs and empty file
                os.makedirs(os.path.dirname(full_path), exist_ok=True)
                if not os.path.exists(full_path):
                    open(full_path, "w").close()
                created.append(f"📄 {path}")

        result = f"✅ Project scaffolded at: {root}\n\nCreated:\n" + "\n".join(created)
        return result


class CommandRunnerInput(BaseModel):
    """Input schema for CommandRunnerTool."""
    command: str = Field(..., description="Shell command to execute")
    working_dir: str = Field(
        default=".",
        description="Working directory for the command"
    )


class CommandRunnerTool(BaseTool):
    """Runs shell commands in a controlled environment."""
    name: str = "command_runner"
    description: str = (
        "Execute a shell command such as 'npm init -y', 'pip install', or 'node server.js'. "
        "Use this to initialize projects, install dependencies, or run scripts. "
        "Commands are executed with a 60-second timeout."
    )
    args_schema: Type[BaseModel] = CommandRunnerInput

    # Blocklisted commands for safety
    BLOCKED_COMMANDS: ClassVar[list[str]] = ["rm -rf /", "sudo rm", "mkfs", "dd if=", ":(){", "fork bomb"]

    def _run(self, command: str, working_dir: str = ".") -> str:
        # Safety check
        for blocked in self.BLOCKED_COMMANDS:
            if blocked in command.lower():
                return f"❌ BLOCKED: Command '{command}' is not allowed for safety reasons."

        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=working_dir,
                capture_output=True,
                text=True,
                timeout=60,
            )

            output = ""
            if result.stdout:
                output += f"📤 STDOUT:\n{result.stdout[:2000]}\n"
            if result.stderr:
                output += f"⚠️ STDERR:\n{result.stderr[:2000]}\n"
            output += f"\n{'✅ Success' if result.returncode == 0 else f'❌ Failed (exit code: {result.returncode})'}"

            return output

        except subprocess.TimeoutExpired:
            return "⏰ Command timed out after 60 seconds."
        except Exception as e:
            return f"❌ Error executing command: {str(e)}"
