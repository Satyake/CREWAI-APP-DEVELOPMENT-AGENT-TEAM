# Engineering Team - TEST BRANCH

This project is a CrewAI workflow that turns a short software requirement into a small Python deliverable set:

- a backend design document
- a self-contained backend Python module
- a simple Gradio demo app
- a Python test module

The current example requirement is an account management system for a trading simulation platform. The input is defined in `src/engineeringteam/main.py`.

## How It Works

The crew runs four tasks in sequence:

1. `design_task` asks the engineering lead to write the backend design.
2. `backend_coding_task` asks the backend engineer to implement the Python module from that design.
3. `frontend_task` asks the frontend engineer to create a simple Gradio app for the backend.
4. `test_task` asks the test engineer to write unit tests for the backend module.

The crew is configured in `src/engineeringteam/crew.py` and uses the YAML files in `src/engineeringteam/config/`.

## Flowchart

```mermaid
flowchart TD
    A[main.py inputs] --> B[Engineeringteam crew]
    B --> C[design_task]
    C --> D[engineering_lead]
    D --> E[output/account_management_design.md]

    E --> F[backend_coding_task]
    F --> G[backend_engineer]
    G --> H[output/account_management.py]

    H --> I[frontend_task]
    I --> J[frontend_engineer]
    J --> K[output/app.py]

    H --> L[test_task]
    L --> M[test_engineer]
    M --> N[output/test_account_management.py]
```

## Project Structure

```text
engineeringteam/
├── README.md
├── AGENTS.md
├── pyproject.toml
├── uv.lock
├── knowledge/
│   └── user_preference.txt
└── src/
    └── engineeringteam/
        ├── __init__.py
        ├── crew.py
        ├── main.py
        ├── config/
        │   ├── agents.yaml
        │   └── tasks.yaml
        └── tools/
            ├── __init__.py
            └── custom_tool.py
```

CrewAI writes generated files to the project-level `output/` directory when the crew runs.

## Agents

The agents are defined in `src/engineeringteam/config/agents.yaml`.

| Agent | Job | Model |
| --- | --- | --- |
| `engineering_lead` | Converts requirements into a detailed module design | `openai/gpt-5.2` |
| `backend_engineer` | Implements the backend module | `openai/gpt-5.2` |
| `frontend_engineer` | Builds a simple Gradio demo app | `openai/gpt-5.4` |
| `test_engineer` | Writes unit tests for the backend module | `openai/gpt-5.4` |

The backend and test agents are configured with safe code execution:

```python
allow_code_execution=True
code_execution_mode="safe"
```

That means Docker must be running before those agents can execute code.

## Tasks And Outputs

The tasks are defined in `src/engineeringteam/config/tasks.yaml`.

| Task | Agent | Output |
| --- | --- | --- |
| `design_task` | `engineering_lead` | `output/{module_name}_design.md` |
| `backend_coding_task` | `backend_engineer` | `output/{module_name}.py` |
| `frontend_task` | `frontend_engineer` | `output/app.py` |
| `test_task` | `test_engineer` | `output/test_{module_name}.py` |

With the current values in `main.py`, the expected output files are:

```text
output/account_management_design.md
output/account_management.py
output/app.py
output/test_account_management.py
```

## Inputs

The crew receives three inputs from `src/engineeringteam/main.py`:

```python
requirements = "..."
module_name = "account_management"
class_name = "AccountManagement"
```

These values are interpolated into the YAML prompts using placeholders such as `{requirements}`, `{module_name}`, and `{class_name}`.

## Setup

From the `engineeringteam` directory:

```bash
pip install uv
crewai install
```

Set your OpenAI API key before running:

```bash
$env:OPENAI_API_KEY="your_api_key_here"
```

Or place it in a `.env` file that CrewAI can load:

```text
OPENAI_API_KEY=your_api_key_here
```

Start Docker before running the crew, because safe code execution depends on it.

## Run

From the `engineeringteam` directory:

```bash
crewai run
```

The CrewAI entry point calls:

```python
Engineeringteam().crew().kickoff(inputs=inputs)
```

## Important Files

- `src/engineeringteam/main.py`: defines the current requirements, module name, class name, and kickoff inputs.
- `src/engineeringteam/crew.py`: wires agents and tasks into a sequential CrewAI process.
- `src/engineeringteam/config/agents.yaml`: defines each agent's role, goal, backstory, and model.
- `src/engineeringteam/config/tasks.yaml`: defines task prompts, task dependencies, and output files.
- `src/engineeringteam/tools/custom_tool.py`: scaffolded custom tool; it is not currently attached to any agent.

## Notes

- The process is sequential, so each task runs in order.
- `backend_coding_task` depends on `design_task`.
- `frontend_task` and `test_task` both depend on `backend_coding_task`.
- The generated backend is expected to be a single self-contained Python module.
- The generated frontend is expected to be raw Python code in `app.py`, without Markdown fences.
- The generated tests are expected to be raw Python code, without Markdown fences.
