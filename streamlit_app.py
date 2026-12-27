"""TrafficSense Streamlit companion for cloud chat and dataset access.

This front end calls the existing FastAPI service. Deploy the API separately
and set TRAFFICSENSE_API_URL in Streamlit secrets for a public deployment.
"""
from __future__ import annotations

import base64
import os
from typing import Any

import pandas as pd
import requests
import streamlit as st


st.set_page_config(page_title="TrafficSense AI", page_icon=":material/traffic:", layout="wide")

API_BASE = str(st.secrets.get("TRAFFICSENSE_API_URL", os.getenv("TRAFFICSENSE_API_URL", "http://127.0.0.1:8000"))).rstrip("/")
DATASET_EXTENSIONS = {"csv", "xlsx", "xls", "json"}
DOCUMENT_EXTENSIONS = {"pdf", "docx", "txt"}
IMAGE_MIME_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}


class APIError(RuntimeError):
    pass


def api_request(method: str, path: str, *, json_body: dict[str, Any] | None = None, files: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> Any:
    try:
        response = requests.request(method, f"{API_BASE}{path}", json=json_body, files=files, headers=headers, timeout=(4, 45))
    except requests.RequestException as exc:
        raise APIError(f"Could not reach the TrafficSense API at {API_BASE}. Check the configured backend URL and server status.") from exc
    if not response.ok:
        try:
            detail = response.json().get("detail", {})
            message = detail.get("message", detail) if isinstance(detail, dict) else detail
        except (ValueError, AttributeError):
            message = response.text.strip() or f"Request failed ({response.status_code})."
        raise APIError(str(message))
    if response.status_code == 204:
        return None
    return response.json()


@st.cache_data(ttl="20s", show_spinner=False)
def load_datasets(api_base: str) -> list[dict[str, Any]]:
    response = requests.get(f"{api_base}/api/datasets", timeout=(4, 20))
    response.raise_for_status()
    return response.json().get("datasets", [])


@st.cache_data(ttl="30s", show_spinner=False)
def load_dashboard(api_base: str, dataset_id: int) -> dict[str, Any]:
    response = requests.get(f"{api_base}/api/dashboard/{dataset_id}", timeout=(4, 30))
    response.raise_for_status()
    return response.json()


def reset_chat() -> None:
    st.session_state.messages = []
    st.session_state.session_id = None
    st.session_state.image_attachment = None
    st.session_state.document_attachment = None


def change_dataset() -> None:
    st.session_state.active_dataset_id = st.session_state.dataset_picker
    reset_chat()


def open_saved_chat(session_id: int) -> None:
    try:
        response = api_request("GET", f"/api/chat/sessions/{session_id}/messages")
        st.session_state.messages = [
            {"role": item["role"], "content": item["content"]} for item in response["messages"]
        ]
        st.session_state.session_id = session_id
    except APIError as exc:
        st.session_state.chat_error = str(exc)


def user_is_admin() -> bool:
    auth_config = st.secrets.get("auth", {})
    allowed_emails = {str(email).strip().lower() for email in st.secrets.get("ADMIN_EMAILS", [])}
    if not auth_config or not allowed_emails:
        return False
    try:
        return bool(st.user.is_logged_in and str(st.user.email).lower() in allowed_emails)
    except (AttributeError, RuntimeError):
        return False


if "messages" not in st.session_state:
    st.session_state.messages = []
if "session_id" not in st.session_state:
    st.session_state.session_id = None
if "active_dataset_id" not in st.session_state:
    st.session_state.active_dataset_id = None
if "chat_error" not in st.session_state:
    st.session_state.chat_error = ""

if pending_dataset := st.session_state.pop("force_dataset_selection", None):
    st.session_state.dataset_picker = pending_dataset

with st.sidebar:
    st.title("TrafficSense AI")
    st.caption("Traffic analysis and assistant")
    try:
        datasets = load_datasets(API_BASE)
    except requests.RequestException:
        datasets = []
        st.error("The TrafficSense API is unavailable. Check the backend URL in Streamlit secrets.", title="API offline")

    dataset_by_id = {int(item["id"]): item for item in datasets}
    dataset_ids: list[int | None] = [None, *dataset_by_id.keys()]
    if st.session_state.active_dataset_id not in dataset_by_id:
        st.session_state.active_dataset_id = next(iter(dataset_by_id), None)
    current_index = dataset_ids.index(st.session_state.active_dataset_id) if st.session_state.active_dataset_id in dataset_ids else 0
    st.selectbox(
        "Dataset context",
        dataset_ids,
        index=current_index,
        format_func=lambda value: "No dataset · general questions" if value is None else f"{dataset_by_id[value]['name']} ({dataset_by_id[value]['rows']:,} rows)",
        key="dataset_picker",
        on_change=change_dataset,
    )
    active_dataset_id = st.session_state.dataset_picker
    st.session_state.active_dataset_id = active_dataset_id
    active_dataset = dataset_by_id.get(active_dataset_id) if active_dataset_id is not None else None
    if active_dataset and active_dataset.get("source") == "sample":
        st.warning("This is synthetic sample data, not live traffic.")

    with st.form("dataset_upload", clear_on_submit=True):
        dataset_file = st.file_uploader("Load a traffic dataset", type=sorted(DATASET_EXTENSIONS), help="CSV, Excel, and JSON records are supported.")
        upload_clicked = st.form_submit_button("Load dataset", width="stretch")
    if upload_clicked:
        if not dataset_file:
            st.warning("Choose a CSV, Excel, or JSON file first.")
        else:
            try:
                loaded = api_request("POST", "/api/datasets/upload", files={"file": (dataset_file.name, dataset_file.getvalue(), dataset_file.type)})
                new_id = int(loaded["dataset"]["id"])
                st.session_state.active_dataset_id = new_id
                st.session_state.force_dataset_selection = new_id
                reset_chat()
                load_datasets.clear()
                st.success(f"Loaded {loaded['dataset']['name']}.")
                st.rerun()
            except APIError as exc:
                st.error(str(exc), title="Dataset upload failed")

    if st.button("Load bundled sample", width="stretch"):
        try:
            sample = api_request("POST", "/api/datasets/sample")
            st.session_state.active_dataset_id = int(sample["dataset"]["id"])
            st.session_state.force_dataset_selection = st.session_state.active_dataset_id
            reset_chat()
            load_datasets.clear()
            st.rerun()
        except APIError as exc:
            st.error(str(exc), title="Sample unavailable")

    st.divider()
    st.button("New chat", icon=":material/edit_square:", width="stretch", on_click=reset_chat)
    if st.session_state.messages or st.session_state.session_id:
        if st.button("Clear conversation", icon=":material/delete_sweep:", width="stretch"):
            session_id = st.session_state.session_id
            if session_id:
                try:
                    api_request("DELETE", f"/api/chat/sessions/{session_id}")
                except APIError as exc:
                    st.error(str(exc), title="Could not clear chat")
                    st.stop()
            reset_chat()
            st.rerun()

    if active_dataset_id is not None:
        st.caption("Recent saved chats")
        try:
            saved_chats = api_request("GET", f"/api/chat/sessions/{active_dataset_id}").get("sessions", [])
            for saved in saved_chats[:8]:
                st.button(str(saved["title"]), key=f"saved_chat_{saved['id']}", type="tertiary", width="stretch", on_click=open_saved_chat, args=(int(saved["id"]),))
        except APIError as exc:
            st.caption(str(exc))

    auth_config = st.secrets.get("auth", {})
    is_admin = user_is_admin()
    if auth_config and not is_admin:
        if st.button("Admin sign in", icon=":material/lock:", width="stretch"):
            st.login()
    elif is_admin and st.button("Log out", width="stretch"):
        st.logout()

    if is_admin:
        view = st.segmented_control("View", ["Chat", "API monitoring"], default="Chat", key="app_view", label_visibility="collapsed")
    else:
        view = "Chat"
        if st.secrets.get("ADMIN_EMAILS"):
            st.caption("API monitoring is limited to signed-in administrator accounts.")


st.title("TrafficSense assistant" if view == "Chat" else "API monitoring")

if view == "API monitoring":
    token = str(st.secrets.get("TRAFFICSENSE_ADMIN_TOKEN", ""))
    if not token:
        st.error("Monitoring token is not configured in Streamlit secrets.", title="Monitoring unavailable")
    else:
        try:
            monitoring = api_request("GET", "/api/ai/monitoring", headers={"X-Admin-Token": token})
            metrics = st.columns(4)
            metrics[0].metric("Active provider", monitoring.get("active_provider") or "Not used yet")
            metrics[1].metric("Model", monitoring.get("model") or "Not configured")
            metrics[2].metric("Requests", monitoring.get("request_count", 0))
            metrics[3].metric("Errors", monitoring.get("error_count", 0))
            st.write(f"Configured: {'Yes' if monitoring.get('configured') else 'No'} · Last successful request: {monitoring.get('last_success') or 'None'}")
            st.write(f"Gemini credential slots configured: {monitoring.get('gemini_key_slots_configured', 0)} · Remote Ollama configured: {'Yes' if monitoring.get('remote_ollama_configured') else 'No'} · Paid fallback enabled: {'Yes' if monitoring.get('paid_fallback_enabled') else 'No'}")
            st.caption(monitoring.get("quota_information", "Quota details are not exposed by the provider."))
            st.subheader("Provider switching history")
            switches = monitoring.get("provider_switches", [])
            if switches:
                st.dataframe(pd.DataFrame(switches), hide_index=True, width="stretch", alt="Recent AI provider changes")
            else:
                st.info("No provider switches have occurred since the backend started.")
        except APIError as exc:
            st.error(str(exc), title="Monitoring request failed")
    st.stop()

try:
    ai_status = api_request("GET", "/api/ai/status")
    if ai_status.get("configured"):
        st.caption(f"{ai_status.get('provider') or 'AI'} · {ai_status.get('model') or ''}")
    else:
        st.warning("No AI provider is configured. Set a Gemini key or an allowed remote fallback on the backend.")
except APIError as exc:
    st.error(str(exc), title="AI status unavailable")

if active_dataset_id is not None:
    try:
        dashboard = load_dashboard(API_BASE, int(active_dataset_id))
        summary = dashboard.get("summary", {})
        kpi_columns = st.columns(4)
        kpi_columns[0].metric("Traffic records", f"{summary.get('total_records', 0):,}")
        kpi_columns[1].metric("Average volume", f"{summary.get('avg_volume', 0):,.1f}")
        kpi_columns[2].metric("Highest traffic location", (summary.get("top_location") or {}).get("location", "Unavailable"))
        kpi_columns[3].metric("Congestion", (summary.get("congestion") or {}).get("status", "Unavailable"))
        trend = dashboard.get("trend") or []
        if trend:
            trend_frame = pd.DataFrame(trend)
            st.echarts_chart(
                {
                    "dataset": {"source": trend_frame[["date", "mean_volume"]]},
                    "tooltip": {"trigger": "axis"},
                    "xAxis": {"type": "category", "name": "Date"},
                    "yAxis": {"type": "value", "name": "Mean traffic volume"},
                    "series": [{"type": "line", "smooth": True, "showSymbol": False, "encode": {"x": "date", "y": "mean_volume"}}],
                },
                height=260,
                alt=f"Average traffic volume over time for {active_dataset.get('name', 'the selected dataset')}",
                key=f"traffic_trend_{active_dataset_id}",
            )
    except (APIError, requests.RequestException, KeyError, TypeError, ValueError) as exc:
        st.info(f"Dataset summary is not available right now: {exc}")
else:
    st.info("No dataset is selected. You can still ask general questions, or load CSV, Excel, or JSON from the sidebar.")

history = st.session_state.messages
suggested_question: str | None = None
if not history:
    st.markdown("Ask about TrafficSense features, data science, Python, SQL, traffic operations, or attach a document or image.")
    suggested_question = st.pills(
        "Try asking",
        ["What can TrafficSense do?", "Explain traffic congestion", "How should I evaluate a forecast?", "How do I map dataset columns?"],
        label_visibility="collapsed",
        key="chat_suggestions",
    )

for item in history:
    with st.chat_message(item["role"]):
        st.markdown(item["content"])
        if item.get("image_bytes"):
            st.image(item["image_bytes"], alt="Traffic image attached to this message")

if st.session_state.chat_error:
    st.error(st.session_state.chat_error, title="Chat request failed")
    st.session_state.chat_error = ""

submission = st.chat_input(
    "Ask any TrafficSense or traffic question",
    accept_file="multiple",
    file_type=["csv", "xlsx", "xls", "json", "pdf", "docx", "txt", "png", "jpg", "jpeg", "webp", "gif"],
    max_upload_size=8,
    submit_mode="disable",
)

if submission is not None or suggested_question:
    question = (submission.text.strip() if submission is not None else str(suggested_question or ""))
    files = list(submission.files) if submission is not None else []
    image_bytes: bytes | None = None
    image_mime_type: str | None = None
    document_bytes: bytes | None = None
    document_filename: str | None = None
    errors = []
    for attachment in files:
        extension = attachment.name.rsplit(".", 1)[-1].lower() if "." in attachment.name else ""
        data = attachment.getvalue()
        if extension in DATASET_EXTENSIONS:
            try:
                loaded = api_request("POST", "/api/datasets/upload", files={"file": (attachment.name, data, attachment.type)})
                active_dataset_id = int(loaded["dataset"]["id"])
                st.session_state.active_dataset_id = active_dataset_id
                st.session_state.force_dataset_selection = active_dataset_id
                st.session_state.messages = []
                st.session_state.session_id = None
                load_datasets.clear()
                load_dashboard.clear()
                if not question:
                    question = "Summarize this traffic dataset and explain its important columns."
                st.success(f"Loaded {loaded['dataset']['name']} for this chat.")
            except APIError as exc:
                errors.append(f"{attachment.name}: {exc}")
        elif extension in IMAGE_MIME_TYPES:
            if image_bytes is not None:
                errors.append("Attach one image per message.")
            else:
                image_bytes = data
                image_mime_type = IMAGE_MIME_TYPES[extension]
        elif extension in DOCUMENT_EXTENSIONS:
            if document_bytes is not None:
                errors.append("Attach one document per message.")
            else:
                document_bytes = data
                document_filename = attachment.name
        else:
            errors.append(f"{attachment.name}: unsupported attachment type.")

    if errors:
        st.error(" ".join(errors), title="Attachment issue")
    elif question or image_bytes or document_bytes:
        if not question:
            question = "Please inspect the attached file and explain the relevant details."
        user_message: dict[str, Any] = {"role": "user", "content": question}
        if image_bytes:
            user_message["image_bytes"] = image_bytes
        if document_filename:
            user_message["content"] += f"\n\nAttached document: {document_filename}"
        st.session_state.messages.append(user_message)
        with st.chat_message("user"):
            st.markdown(user_message["content"])
            if image_bytes:
                st.image(image_bytes, alt="User-provided traffic image for analysis")
        with st.chat_message("assistant"):
            with st.spinner("Checking the dataset and preparing a grounded answer…"):
                body: dict[str, Any] = {
                    "dataset_id": active_dataset_id,
                    "message": question,
                    "session_id": st.session_state.session_id,
                    "history": [{"role": entry["role"], "content": entry["content"]} for entry in st.session_state.messages[:-1][-8:]],
                }
                if image_bytes and image_mime_type:
                    body["image_base64"] = base64.b64encode(image_bytes).decode("ascii")
                    body["image_mime_type"] = image_mime_type
                if document_bytes and document_filename:
                    body["document_base64"] = base64.b64encode(document_bytes).decode("ascii")
                    body["document_filename"] = document_filename
                try:
                    result = api_request("POST", "/api/chat", json_body=body)
                    st.session_state.session_id = result.get("session_id")
                    answer = str(result.get("answer", "The assistant returned an empty response."))
                    st.markdown(answer)
                    st.session_state.messages.append({"role": "assistant", "content": answer})
                    if active_dataset_id is not None:
                        st.rerun()
                except APIError as exc:
                    st.session_state.chat_error = str(exc)
                    st.session_state.messages.pop()
                    st.rerun()
