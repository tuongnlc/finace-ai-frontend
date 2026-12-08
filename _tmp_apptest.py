import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import streamlit as st

from components.chat.floating_chat import FloatingChat

st.session_state["floating_chat__pending"] = "xin chao"
FloatingChat().render()
