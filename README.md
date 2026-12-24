# AcadOS | Early academic support

> **“If I attend every remaining lecture, can I still reach 75%?”**

Rohan has attended 95 of 155 lectures. With 75 left, even perfect attendance takes him to **170/230, or 73.91%**. Which subjects can he still recover, and when should his mentor step in?

AcadOS helps students explore those choices and gives mentors a way to review a plan, offer a meeting and follow up.

**[Open the AcadOS live demo](https://ram-number-spec-shell.trycloudflare.com/)** · [Run it locally](#run-the-full-demo)

The Cloudflare link is temporary. If the demo is offline, follow the setup below. All student records are synthetic and policy documents are illustrative. Please use fictional data throughout.

## Try both sides of the same case

| Role | Demo email | First step |
| --- | --- | --- |
| Student · Rohan Verma | `rohan.verma@acados.edu.demo` | Open **Ask AcadOS** and ask the question above. |
| Mentor · Siddharth Joshi | `siddharth.joshi@acados.edu.demo` | Find Rohan in your assigned students and review his attendance and assessments. |

Ask the demo host for the password for each role.

1. **Change the scenario.** Ask “What if I miss five lectures?” Compare the projection with the best possible outcome.
2. **Check the evidence.** Open **How this answer was generated** to see which tools ran and whether a language model was used.
3. **Plan the follow-up.** Switch to the mentor account, review the support plan and offer a meeting. Track the outcome after the meeting.

## How an answer comes together

| Question | What AcadOS does |
| --- | --- |
| Can I still reach my attendance target? | LangGraph routes the request to Python tools that calculate the target from attendance records and remaining lectures. |
| What should I practise? | The system retrieves relevant syllabus passages for practice questions. Students can inspect the cited sources. |
| What if Ollama is offline? | Record calculations and keyword search still work. Model-generated coaching is optional. |

The React interface uses Vite, Tailwind and Recharts. FastAPI checks roles and mentor assignments. SQLite stores records and supports scoped private-note searches. Chroma indexes documents for retrieval. LangChain connects to local models through Ollama.

## Run the full demo

Use Python 3.12 and Node.js with npm. For optional local inference, run Ollama with `qwen3:0.6b` and `nomic-embed-text`. In Windows PowerShell, start at the repository root.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe -B local_release.py --check
.\.venv\Scripts\python.exe -B local_release.py
~~~

Choose three distinct demo passwords when prompted. Each role shares one password across its accounts. Keep the administrator password private. Each launch creates a fresh temporary SQLite database and Chroma index.

### Share a temporary demo

The launcher serves React and FastAPI together on 127.0.0.1 port 8019. Login sessions require HTTPS. To make the demo publicly accessible, install Cloudflare Tunnel and run this command in a second terminal.

~~~powershell
cloudflared tunnel --protocol http2 --edge-ip-version 4 --url http://127.0.0.1:8019
~~~

Open the generated HTTPS URL. Stop the tunnel after the demo and update the link above if the URL changes. Never expose the Ollama port. This setup is for demonstrations only.

## Run the tests

~~~powershell
.\.venv\Scripts\python.exe -B -m pytest backend/tests -q
~~~

Tests use temporary synthetic data and simulated inference. They do not measure live model quality.
