"""The production server. Render starts it with:

    uvicorn app.production:app

(In development, keep using `fastapi dev app/main.py` and Vite.)
"""

from app.site import create_site

app = create_site()
