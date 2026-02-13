# AyurSutra — Panchakarma Patient Management (Demo)

Simple Flask demo implementing:
- Login (admin / therapist / patient)
- Prakriti (Dosha) assessment with backend scoring
- Simple scheduling (auto-assign next day/time)
- In-app notifications and basic feedback loop

Run (Windows PowerShell):
```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Demo users:
- admin / admin (admin)
- therapist1 / therapist (therapist)
- patient1 / patient (patient)

Notes:
- This is a minimal demo to showcase UI and features. For production, add secure password hashing, authentication, background workers for SMS/email, and robust scheduling logic.
