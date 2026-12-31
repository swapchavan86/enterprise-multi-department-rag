"""Role-aware Streamlit navigation for Microsoft Entra identities."""
import os
import sys
from pathlib import Path

import streamlit as st
from dotenv import dotenv_values

# `streamlit run frontend/app.py` puts only frontend/ on sys.path, not the repo root.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# The UI reads os.environ, so load its settings from the same .env the API uses.
# Real environment variables win; blank entries are skipped so code defaults apply.
for key, value in dotenv_values(REPO_ROOT / ".env").items():
    if value and key.startswith(("AUTH_MODE", "ENTRA_", "RAG_API_", "LOCAL_DEMO_")):
        os.environ.setdefault(key, value)

from frontend.auth import require_auth

st.set_page_config(
    page_title="Enterprise Multi-Department RAG",
    page_icon="🏢",
    layout="wide",
    initial_sidebar_state="expanded",
)

identity = require_auth()
roles = set(identity.get("roles", []))
if not (identity.get("is_admin") or identity.get("is_employee") or identity.get("departments")):
    st.error("Your Microsoft Entra account does not have an application role assigned.")
    st.stop()

if st.sidebar.button("Sign out"):
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.rerun()

root = Path(__file__).resolve().parent
pages = [
    st.Page(str(root / "home.py"), title="Home", icon="🏠", default=True),
]
if identity.get("is_admin") or identity.get("departments"):
    pages.append(st.Page(str(root / "pages" / "1_Document_Ingestion.py"), title="Document Ingestion", icon="📄"))
    pages.append(st.Page(str(root / "pages" / "3_Knowledge_Base.py"), title="Knowledge Base", icon="🗂️"))
pages.append(st.Page(str(root / "pages" / "2_Enterprise_Chat.py"), title="Enterprise Chat", icon="💬"))
st.navigation(pages).run()
