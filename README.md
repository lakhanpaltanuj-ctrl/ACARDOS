# AcadOS

Early academic support for students and mentors. This hackathon demo uses synthetic student records and illustrative policy documents. Do not enter real student data.

**[Open the AcadOS live demo](https://ram-number-spec-shell.trycloudflare.com/)**

This temporary link works while the demo server and Cloudflare tunnel are running.

## What to try

- Compare attendance projections, assessment trends and recovery options.
- Review assigned students, approve a support plan, offer a meeting and track follow-up outcomes.
- Practise with questions extracted from available syllabus passages.
- Inspect source citations and the agent trace in Ask AcadOS.

## Run the full demo

Use Python 3.12, Node.js with npm, and optionally a local Ollama service with qwen3:0.6b and nomic-embed-text. Run from the repository root in Windows PowerShell.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe -B local_release.py --check
.\.venv\Scripts\python.exe -B local_release.py
~~~

Enter three distinct private demo passwords when prompted. The launcher serves the built React UI and FastAPI together on 127.0.0.1 port 8019. Login sessions require HTTPS. For a temporary public demo, only after choosing private passwords and accepting public exposure, use a second terminal with Cloudflare Tunnel installed.

~~~powershell
cloudflared tunnel --protocol http2 --edge-ip-version 4 --url http://127.0.0.1:8019
~~~

Open the generated HTTPS URL. Stop the tunnel after the demo. Never expose the Ollama port. Each launcher run uses a fresh temporary SQLite database and Chroma index. Demo roles share one password per role. This setup is unsuitable for production.

Try rohan.verma@acados.edu.demo as student and siddharth.joshi@acados.edu.demo as assigned mentor. Keep the administrator password private.

## Architecture and tests

React, Vite, Tailwind and Recharts provide the interface. FastAPI enforces roles and mentor assignments. LangGraph coordinates deterministic academic tools, document retrieval and optional LangChain/Ollama study coaching. Keyword retrieval and tool-only answers remain available when model services are unavailable. Private notes use scoped SQLite search.

~~~powershell
.\.venv\Scripts\python.exe -B -m pytest backend/tests -q
~~~

Tests use temporary synthetic data and simulated inference. They do not validate live model quality.
