# Florence Ops Assistant

Internal AI workflow assistant that helps healthcare staffing ops fill shifts safely:

- retrieve facility credentialing policies (RAG)
- screen clinicians for expiry / license / availability risk
- rank eligible candidates with explainable blockers
- draft grounded outreach

## Stack

- Backend: FastAPI + optional OpenAI tool-calling agent
- Frontend: Vite + React + TypeScript
- Data: mocked clinicians, facilities, and policy docs

## Run

See root README.md
