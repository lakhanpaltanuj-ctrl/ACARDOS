<div align="center">

# AcadOS

**What can I still change this semester?**

Explore your attendance, check the evidence and plan your next move with a mentor.

<a href="https://ram-number-spec-shell.trycloudflare.com/"><strong>Launch live demo ↗</strong></a> &nbsp; · &nbsp; <a href="https://youtu.be/eHEQ9SgyJAU"><strong>▶ Watch on YouTube</strong></a> &nbsp; · &nbsp; <a href="#demo-accounts">Demo accounts</a> &nbsp; · &nbsp; <a href="#run-the-full-demo">Setup</a>

<a href="https://youtu.be/eHEQ9SgyJAU"><img src="https://i.ytimg.com/vi/eHEQ9SgyJAU/mqdefault.jpg" width="480" alt="Watch the AcadOS walkthrough on YouTube"></a>

</div>

## Demo accounts

[Open AcadOS](https://ram-number-spec-shell.trycloudflare.com/) and sign in as Rohan first. Then switch to his mentor to see the same case from the other side.

| Role | Institutional email | Demo password |
| :--- | :--- | :--- |
| **Student** | `rohan.verma@acados.edu.demo` | `AcadOS_Student#2026_Learn!` |
| **Faculty mentor** | `siddharth.joshi@acados.edu.demo` | `AcadOS_Faculty#2026_Mentor!` |

> [!NOTE]
> These accounts are shared. Student records are synthetic and policies are illustrative. Use fictional data only. The Cloudflare link is temporary. If the server is offline, [watch the video](https://youtu.be/eHEQ9SgyJAU) or [run the demo locally](#run-the-full-demo).

## Can Rohan still reach 75%?

Rohan has attended **95 of 155 lectures**. With **75 lectures left**, here is what each choice means for his final attendance.

<table>
<tr>
<td align="center" width="33%">Today<br><strong>61.29%</strong><br><sub>95 of 155</sub></td>
<td align="center" width="34%">Miss five, attend the rest<br><strong>71.74%</strong><br><sub>165 of 230</sub></td>
<td align="center" width="33%">Attend every lecture<br><strong>73.91%</strong><br><sub>170 of 230</sub></td>
</tr>
</table>

Even perfect attendance leaves Rohan **three lectures short** of the 173 he needs. He can still plan his week by asking **“Which subjects can I bring up to 75%?”**

### Try the student and mentor views

| As Rohan Verma | As Prof. Siddharth Joshi |
| --- | --- |
| Open **Ask AcadOS** and ask which subjects can still reach 75%. | Find Rohan in your assigned students and compare his attendance with his assessment trends. |
| Ask “What if I miss five lectures?” and compare the projection with the example above. | Review the proposed support plan and offer a meeting. |
| Open **How this answer was generated** to inspect the tools and sources behind the answer. | Record the outcome and decide what to check at the next meeting. |

## How AcadOS answers a question

**Attendance calculations** · LangGraph routes the question to Python tools that use the student’s records and remaining lectures. The trace shows which tools ran and whether a language model contributed.

**Study support** · AcadOS retrieves relevant syllabus passages for practice questions. Students can follow citations back to the source. If Ollama is offline, keyword search and record calculations still work.

<details>
<summary><strong>Explore the technology stack</strong></summary>

| Layer | Tools and responsibilities |
| --- | --- |
| Interface | React, Vite, Tailwind and Recharts display schedules, trends and projections. |
| Access | FastAPI checks roles and mentor assignments. |
| Records and retrieval | SQLite stores records and supports scoped note searches. Chroma indexes documents. |
| Agents | LangGraph coordinates tools. LangChain connects to local models through Ollama. |

</details>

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

Choose three distinct passwords of 20–72 ASCII characters when prompted. Use fresh values for your own instance. Each role shares one password across its accounts. Keep the administrator password private. Each launch creates a fresh temporary SQLite database and Chroma index.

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

---

[Back to top](#acados) · [Live demo](https://ram-number-spec-shell.trycloudflare.com/) · [YouTube walkthrough](https://youtu.be/eHEQ9SgyJAU)
