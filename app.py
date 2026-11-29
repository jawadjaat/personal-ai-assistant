
import streamlit as st
import streamlit.components.v1 as components
import requests
import json
import os
import time

from voice_assistant import transcribe_audio

from gmail_service import (
    build_auth_url, create_oauth_state, verify_oauth_state,
    exchange_code, refresh_access_token,
    list_recent_emails, search_emails, read_email,
    create_email_draft, send_email
)


from tools import calculate, TOOLS, execute_tool
from agent_planner import create_plan, load_tasks, update_step, get_progress


from memory import (
    initialize_memory,
    save_message,
    get_history,
    clear_history,
    save_memory,
    get_memories,
    delete_memory,
    extract_and_save_memory
)

# ==========================================
# CONFIGURATION
# ==========================================

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen2.5:3b"

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-20b"


def get_groq_api_key():
    try:
        key = st.secrets.get("GROQ_API_KEY", "")
    except Exception:
        key = ""

    return key or os.getenv("GROQ_API_KEY", "")


def groq_chat(messages, tools=None, max_completion_tokens=700):
    api_key = get_groq_api_key()

    if not api_key:
        raise RuntimeError("GROQ_API_KEY is missing from Streamlit Secrets.")

    payload = {
        "model": GROQ_MODEL,
        "messages": messages,
        "temperature": 0.5,
        "max_completion_tokens": max_completion_tokens
    }

    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
        payload["parallel_tool_calls"] = False

    response = requests.post(
        GROQ_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        json=payload,
        timeout=120
    )

    response.raise_for_status()

    result = response.json()
    choices = result.get("choices", [])

    if not choices:
        raise RuntimeError("Groq returned an empty response.")

    return choices[0].get("message", {})

SYSTEM_PROMPT = """
You are My Smart AI Assistant.

The user's name is JB.
You are a helpful personal AI assistant.

Rules:
1. Help with questions, planning, emails and messages.
2. Use simple language.
3. Support Urdu and English.
4. Reply in the language used by the user.
5. Use saved personal memories when relevant.
6. Never claim that you sent an email or message.
7. Give concise and useful answers.
8. Avoid unnecessary explanations.
"""

# ==========================================
# PAGE SETTINGS
# ==========================================

st.set_page_config(
    page_title="My Smart AI Assistant",
    page_icon="🤖",
    layout="centered"
)

# ==========================================
# INITIALIZE DATABASE
# ==========================================

initialize_memory()


# ==========================================
# LOAD CHAT HISTORY
# ==========================================

def load_chat_history():
    return [
        {"role": role, "content": content}
        for role, content in get_history(limit=20)
    ]


if "messages" not in st.session_state:
    st.session_state.messages = load_chat_history()


# ==========================================
# AI FUNCTION WITH PERSONAL MEMORY
# ==========================================

def ask_ai():

    memories = get_memories()

    memory_text = "\n".join(
        [f"- {fact}" for memory_id, fact in memories]
    )

    personalized_prompt = SYSTEM_PROMPT

    if memory_text:
        personalized_prompt += f"""

PERSONAL MEMORY:

The following facts were saved by the user.
Use them when relevant to answer questions.

{memory_text}
"""

    conversation = [
        {
            "role": "system",
            "content": personalized_prompt
        }
    ]

    conversation.extend(
        st.session_state.messages[-10:]
    )

    max_tool_rounds = 5
    max_total_tool_calls = 10
    total_tool_calls = 0

    for step in range(max_tool_rounds + 1):

        if get_groq_api_key():
            assistant_message = groq_chat(
                conversation,
                tools=TOOLS
            )
        else:
            response = requests.post(
                OLLAMA_URL,
                json={
                    "model": MODEL,
                    "messages": conversation,
                    "tools": TOOLS,
                    "stream": False,
                    "think": False,
                    "options": {
                        "num_predict": 500,
                        "num_ctx": 4096,
                        "temperature": 0.5
                    }
                },
                timeout=600
            )

            response.raise_for_status()
            data = response.json()
            assistant_message = data.get("message", {})

        tool_calls = assistant_message.get("tool_calls", [])

        if not tool_calls:
            answer = assistant_message.get("content", "").strip()

            if not answer:
                return "AI returned an empty response."

            return answer

        if step >= max_tool_rounds:
            return "Agent reached the maximum tool-calling rounds."

        conversation.append({
            "role": "assistant",
            "content": assistant_message.get("content"),
            "tool_calls": tool_calls
        })

        for tool_call in tool_calls:

            if total_tool_calls >= max_total_tool_calls:
                return "Agent reached the maximum tool-call limit."

            function_data = tool_call.get("function", {})
            tool_name = function_data.get("name")
            arguments = function_data.get("arguments", {})

            try:
                if isinstance(arguments, str):
                    arguments = json.loads(arguments)

                if not isinstance(arguments, dict):
                    raise ValueError("Tool arguments must be a JSON object.")

                result = execute_tool(tool_name, arguments)

            except Exception as error:
                result = f"Tool execution error: {error}"

            total_tool_calls += 1

            conversation.append({
                "role": "tool",
                "tool_call_id": tool_call.get("id"),
                "content": str(result)
            })

    return "Agent completed its tool-calling process."


def process_prompt(prompt):

    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    save_message("user", prompt)

    # Automatically extract and save personal memories
    try:
        memory_saved = extract_and_save_memory(prompt)

        if memory_saved:
            print("Personal memory saved automatically.")

    except Exception as error:
        print(f"Automatic memory error: {error}")

    try:

    # Detect simple calculation requests
        lower_prompt = prompt.lower()

        calculation_words = [
            "calculate",
            "what is",
            "how much is",
            "solve",
            "plus",
            "minus",
            "multiply",
            "divide"
        ]

        if any(word in lower_prompt for word in calculation_words):

        # Extract mathematical expression from the prompt
            import re

            expression = re.sub(
                r"[^0-9+\-*/().% ]",
                "",
                prompt
            ).strip()

            if expression and any(char in expression for char in "+-*/%"):
                answer = f"Calculator result: {calculate(expression)}"
            else:
                answer = ask_ai()

        else:
            answer = ask_ai()

    except requests.exceptions.Timeout:

        answer = "AI response timed out. Please try again."

    except requests.exceptions.RequestException as error:

        answer = f"Connection error: {error}"

    st.session_state.messages.append({
        "role": "assistant",
        "content": answer
    })

    save_message("assistant", answer)

    return answer


# ==========================================
# SIDEBAR
# ==========================================

st.sidebar.title("🤖 My AI Assistant")

st.sidebar.write("Your personal AI workspace")

mode = st.sidebar.selectbox(
    "Choose a feature",
    [
        "AI Chat",
        "Voice Assistant",
        "Email & Message Generator",
        "WhatsApp AI Helper",
        "Gmail Automation",
        "Daily Task Planner",
        "AI Agent Planner"
    ]
)

st.sidebar.divider()

st.sidebar.success("SQLite Memory Connected")

st.sidebar.write(
    f"Saved messages: {len(get_history(limit=10000))}"
)

# ==========================================
# PERSONAL MEMORY MANAGEMENT
# ==========================================

st.sidebar.divider()

st.sidebar.subheader("🧠 Personal Memory")

st.sidebar.caption(
    "Save important facts for your AI to remember."
)

new_memory = st.sidebar.text_input(
    "Save something about me",
    placeholder="Example: I prefer Urdu language."
)

if st.sidebar.button("💾 Save Memory"):

    if new_memory.strip():

        save_memory(new_memory.strip())

        st.sidebar.success("Memory saved!")

        st.rerun()

    else:

        st.sidebar.warning("Please enter a memory.")

# Show saved memories

memories = get_memories()

st.sidebar.write(
    f"Saved personal memories: {len(memories)}"
)

for memory_id, fact in memories:

    with st.sidebar.expander(fact):

        if st.button(
            "Delete Memory",
            key=f"delete_{memory_id}"
        ):

            delete_memory(memory_id)

            st.rerun()


# ==========================================
# CLEAR CONVERSATION HISTORY
# ==========================================

if st.sidebar.button("Clear Conversation Memory"):

    clear_history()

    st.session_state.messages = []

    st.rerun()


# ==========================================
# MAIN HEADING
# ==========================================

st.title("🤖 My Smart AI Assistant")

st.caption(
    "Powered by Ollama + Qwen2.5 + SQLite + Personal Memory"
)


# ==========================================
# AI CHAT
# ==========================================

if mode == "AI Chat":

    st.subheader("Chat with your AI")

    for message in st.session_state.messages:

        with st.chat_message(message["role"]):

            st.markdown(message["content"])

    user_input = st.chat_input(
        "Ask me anything..."
    )

    if user_input:

        with st.spinner("AI is thinking..."):

            answer = process_prompt(user_input)

        st.rerun()


# ==========================================
# EMAIL GENERATOR
# ==========================================

elif mode == "Email & Message Generator":

    st.subheader("📧 Email & Message Generator")

    message_type = st.selectbox(
        "Select message type",
        [
            "Professional Email",
            "Job Application",
            "Leave Application",
            "WhatsApp Message",
            "Custom Message"
        ]
    )

    purpose = st.text_input("Purpose")

    details = st.text_area("Important details")

    tone = st.selectbox(
        "Choose tone",
        ["Professional", "Formal", "Friendly"]
    )

    if st.button("Generate Message", type="primary"):

        if purpose.strip() and details.strip():

            prompt = f"""
            Write a complete message draft.

            Type: {message_type}
            Purpose: {purpose}
            Details: {details}
            Tone: {tone}

            Only prepare the draft.
            Do not send it.
            Keep it clear and professional.
            """

            with st.spinner("Generating your message..."):

                answer = process_prompt(prompt)

            st.success("Message generated!")

            st.markdown(answer)

        else:

            st.warning(
                "Please enter the purpose and details."
            )


# ==========================================
# DAILY PLANNER
# ==========================================




elif mode == "WhatsApp AI Helper":

    import re
    import urllib.parse

    st.subheader("WhatsApp AI Helper")
    st.write("AI se message banayein, edit karein aur WhatsApp par khud send karein.")

    recipient = st.text_input(
        "Recipient WhatsApp number",
        placeholder="923001234567",
        help="Country code ke sath number likhein. Example: 923001234567"
    )

    language = st.selectbox(
        "Message language",
        ["Urdu", "English", "Urdu + English"]
    )

    purpose = st.text_input(
        "Message purpose",
        placeholder="Example: Job application follow-up"
    )

    details = st.text_area(
        "Message details",
        placeholder="Message mein kya kehna hai? Tafseel likhein..."
    )

    tone = st.selectbox(
        "Message tone",
        ["Friendly", "Professional", "Formal", "Casual"]
    )

    if st.button("Generate WhatsApp Message", type="primary"):

        if not purpose.strip() or not details.strip():
            st.warning("Please message purpose aur details enter karein.")

        else:
            prompt = f"""
            Write a natural WhatsApp message.
            Language: {language}
            Purpose: {purpose}
            Details: {details}
            Tone: {tone}

            Make it concise, natural and ready to send.
            Return only the message text.
            Do not send the message.
            """

            try:
                with st.spinner("AI message bana raha hai..."):
                    answer = process_prompt(prompt)

                st.session_state["whatsapp_draft"] = answer.strip()
                st.session_state["whatsapp_message_editor"] = answer.strip()
                st.success("WhatsApp message generated!")

            except Exception as error:
                st.error(f"Message generation failed: {error}")

    draft = st.session_state.get("whatsapp_draft", "")

    if draft:
        st.markdown("### Your WhatsApp Message")

        edited_message = st.text_area(
            "Message (you can edit it)",
            key="whatsapp_message_editor",
            height=180
        )

        st.caption("Copy ke liye neeche message ke copy icon par click karein.")
        st.code(edited_message, language=None)

        digits = re.sub(r"\D", "", recipient)

        if st.button("Open WhatsApp", type="primary"):

            if not recipient.strip():
                st.warning("Recipient number enter karein.")

            elif not (8 <= len(digits) <= 15):
                st.warning("Number country code ke sath 8 se 15 digits ka hona chahiye.")

            elif not edited_message.strip():
                st.warning("Message empty hai.")

            else:
                encoded_message = urllib.parse.quote(edited_message.strip())
                whatsapp_url = f"https://wa.me/{digits}?text={encoded_message}"

                st.link_button(
                    "Continue to WhatsApp",
                    whatsapp_url,
                    type="primary"
                )

                st.info("WhatsApp mein message check karein aur Send khud press karein.")


elif mode == "Gmail Automation":

    st.subheader("Gmail Automation")

    try:
        gmail_client_id = st.secrets["GMAIL_CLIENT_ID"]
        gmail_client_secret = st.secrets["GMAIL_CLIENT_SECRET"]
        gmail_redirect_uri = st.secrets["GMAIL_REDIRECT_URI"]
    except Exception:
        st.error("Gmail credentials are missing from Streamlit Secrets.")
        st.stop()

    # Handle Google OAuth callback
    if "gmail_oauth_state" not in st.session_state:
        st.session_state.gmail_oauth_state = None

    if "gmail_access_token" not in st.session_state:
        st.session_state.gmail_access_token = None

    if "gmail_refresh_token" not in st.session_state:
        st.session_state.gmail_refresh_token = None

    if "gmail_expires_at" not in st.session_state:
        st.session_state.gmail_expires_at = 0

    if "gmail_pending_draft_id" not in st.session_state:
        st.session_state.gmail_pending_draft_id = None

    auth_code = st.query_params.get("code")
    returned_state = st.query_params.get("state")

    if auth_code:
        if returned_state and verify_oauth_state(
            returned_state, gmail_client_secret
        ):
            try:
                token_data = exchange_code(
                    auth_code,
                    gmail_client_id,
                    gmail_client_secret,
                    gmail_redirect_uri
                )

                st.session_state.gmail_access_token = token_data["access_token"]
                st.session_state.gmail_refresh_token = token_data.get("refresh_token")
                st.session_state.gmail_expires_at = (
                    time.time() + token_data.get("expires_in", 3600) - 60
                )
                st.session_state.gmail_oauth_state = None
                st.query_params.clear()
                st.success("Gmail connected successfully!")
                st.rerun()

            except Exception as error:
                st.error(f"Google authentication failed: {error}")
        else:
            st.error("OAuth state did not match. Please connect Gmail again.")

    # Refresh expired access token
    if (
        st.session_state.gmail_access_token
        and time.time() >= st.session_state.gmail_expires_at
    ):
        try:
            if not st.session_state.gmail_refresh_token:
                raise RuntimeError("Reconnect Gmail to continue.")

            refreshed = refresh_access_token(
                st.session_state.gmail_refresh_token,
                gmail_client_id,
                gmail_client_secret
            )

            st.session_state.gmail_access_token = refreshed["access_token"]
            st.session_state.gmail_expires_at = (
                time.time() + refreshed.get("expires_in", 3600) - 60
            )

        except Exception as error:
            st.session_state.gmail_access_token = None
            st.error(f"Gmail session expired. Please reconnect: {error}")

    access_token = st.session_state.gmail_access_token

    if not access_token:
        import secrets as secure_secrets

        st.info("Connect your Gmail account to continue.")

        if st.button("Generate Gmail Connection Link", type="primary"):
            state = create_oauth_state(gmail_client_secret)

            auth_url = build_auth_url(
                gmail_client_id,
                gmail_redirect_uri,
                state
            )

            st.session_state.gmail_auth_url = auth_url

        if st.session_state.get("gmail_auth_url"):
            st.link_button(
                "Continue with Google",
                st.session_state.gmail_auth_url
            )

    else:
        st.success("Gmail is connected.")

        if st.button("Disconnect Gmail"):
            for key in [
                "gmail_access_token",
                "gmail_refresh_token",
                "gmail_expires_at",
                "gmail_pending_draft_id",
                "gmail_oauth_state",
                "gmail_auth_url"
            ]:
                st.session_state.pop(key, None)
            st.rerun()

        st.divider()

        # Recent emails
        st.write("### Recent Emails")

        if st.button("Refresh Inbox"):
            st.session_state.gmail_recent = list_recent_emails(access_token)

        if "gmail_recent" not in st.session_state:
            st.session_state.gmail_recent = []

        try:
            if not st.session_state.gmail_recent:
                st.session_state.gmail_recent = list_recent_emails(access_token)

            for item in st.session_state.gmail_recent:
                st.write(f"**{item['subject']}**")
                st.caption(f"From: {item['from']} | {item['date']}")

        except Exception as error:
            st.error(f"Could not load inbox: {error}")

        st.divider()

        # Search emails
        st.write("### Search Emails")
        search_query = st.text_input(
            "Gmail search",
            placeholder="Example: from:someone@gmail.com"
        )

        if st.button("Search Gmail"):
            if search_query.strip():
                try:
                    st.session_state.gmail_search_results = search_emails(
                        access_token, search_query.strip()
                    )
                except Exception as error:
                    st.error(f"Search failed: {error}")
            else:
                st.warning("Enter a search query.")

        for item in st.session_state.get("gmail_search_results", []):
            st.write(f"**{item['subject']}**")
            st.caption(f"From: {item['from']} | {item['date']}")
            if st.button("Read this email", key=f"read_{item['id']}"):
                try:
                    st.session_state.gmail_read_email = read_email(
                        access_token, item["id"]
                    )
                except Exception as error:
                    st.error(f"Could not read email: {error}")

        if st.session_state.get("gmail_read_email"):
            email_data = st.session_state.gmail_read_email
            st.write("### Email Details")
            st.write("**Subject:**", email_data["subject"])
            st.write("**From:**", email_data["from"])
            st.write("**To:**", email_data["to"])
            st.write("**Date:**", email_data["date"])
            st.text_area(
                "Email body",
                email_data["body"],
                height=220,
                disabled=True
            )

        st.divider()

        # Create a draft
        st.write("### Create Email Draft")

        with st.form("gmail_draft_form"):
            recipient = st.text_input("Recipient email")
            subject = st.text_input("Subject")
            body = st.text_area("Email message", height=180)
            create_clicked = st.form_submit_button("Create Gmail Draft")

        if create_clicked:
            if recipient.strip() and subject.strip() and body.strip():
                try:
                    draft = create_email_draft(
                        access_token,
                        recipient.strip(),
                        subject.strip(),
                        body.strip()
                    )
                    st.session_state.gmail_pending_draft_id = draft["id"]
                    st.success("Draft created in your Gmail account.")
                except Exception as error:
                    st.error(f"Draft creation failed: {error}")
            else:
                st.warning("Please complete recipient, subject and message.")

        # Explicit human confirmation before sending
        pending_id = st.session_state.gmail_pending_draft_id

        if pending_id:
            st.divider()
            st.write("### Send Confirmation")
            st.warning(
                "This action will send the selected draft from your Gmail account."
            )

            confirmed = st.checkbox(
                "I have reviewed the draft and want to send it.",
                key="gmail_send_confirm"
            )

            if st.button("Confirm & Send Email", type="primary"):
                if not confirmed:
                    st.warning("Please confirm before sending.")
                else:
                    try:
                        send_email(access_token, pending_id)
                        st.session_state.gmail_pending_draft_id = None
                        st.success("Email sent successfully!")
                        st.rerun()
                    except Exception as error:
                        st.error(f"Email sending failed: {error}")


elif mode == "Voice Assistant":

    st.subheader("Voice Assistant")
    st.write("Speak in Urdu or English and let your AI assistant respond.")

    groq_key = get_groq_api_key()

    if not groq_key:
        st.warning(
            "Groq API key is missing. Add a valid GROQ_API_KEY "
            "in Streamlit Cloud Secrets to use voice recognition."
        )

    audio_recording = st.audio_input(
        "Record your voice",
        key="voice_audio_input"
    )

    if st.button(
        "Send Voice to AI",
        type="primary",
        disabled=(audio_recording is None or not groq_key)
    ):
        try:
            with st.spinner("Converting your voice to text..."):
                transcript = transcribe_audio(
                    audio_recording,
                    groq_key
                )

            st.session_state.voice_transcript = transcript

            with st.spinner("AI is preparing your answer..."):
                answer = process_prompt(transcript)

            st.session_state.voice_answer = answer

        except requests.exceptions.HTTPError as error:
            status = getattr(error.response, "status_code", None)

            if status == 401:
                st.error(
                    "Groq API key is invalid or unauthorized. "
                    "Check your GROQ_API_KEY in Streamlit Secrets."
                )
            else:
                st.error(
                    f"Voice service returned an HTTP error: {status}"
                )

        except Exception as error:
            st.error(f"Voice Assistant error: {error}")

    transcript = st.session_state.get("voice_transcript", "")
    answer = st.session_state.get("voice_answer", "")

    if transcript:
        st.divider()
        st.write("### You said")
        st.info(transcript)

    if answer:
        st.write("### AI Response")
        st.markdown(answer)

        voice_language = st.selectbox(
            "Answer voice language",
            ["Urdu", "English"],
            key="voice_tts_language"
        )

        if st.button("Speak AI Answer", key="voice_speak_answer"):
            language_code = (
                "ur-PK" if voice_language == "Urdu" else "en-US"
            )

            speech_script = f"""
            <script>
            const text = {json.dumps(answer, ensure_ascii=False)};
            const language = {json.dumps(language_code)};

            if ("speechSynthesis" in window) {{
                window.speechSynthesis.cancel();

                const utterance = new SpeechSynthesisUtterance(text);
                utterance.lang = language;
                utterance.rate = 1;

                window.speechSynthesis.speak(utterance);
            }} else {{
                document.body.innerText =
                    "Speech output is not supported by this browser.";
            }}
            </script>
            """

            components.html(speech_script, height=0)

    st.caption(
        "Voice recognition uses Groq. Spoken replies use your browser's "
        "available speech voices."
    )


elif mode == "AI Agent Planner":

    st.subheader("AI Agent Task Planner")

    goal = st.text_area(
        "What goal do you want to achieve?",
        placeholder="Example: Learn Python in 30 days"
    )

    if st.button("Generate AI Plan"):

        if not goal.strip():
            st.warning("Please enter your goal.")

        else:
            with st.spinner("AI is creating your plan..."):
                try:
                    planner_messages = [
                        {
                            "role": "user",
                            "content": (
                                "Break this goal into 4 to 7 practical steps. "
                                "Return only a numbered list.\nGoal: " + goal
                            )
                        }
                    ]

                    if get_groq_api_key():
                        planner_message = groq_chat(
                            planner_messages,
                            max_completion_tokens=500
                        )
                        plan_text = planner_message.get("content", "") or ""
                    else:
                        response = requests.post(
                            OLLAMA_URL,
                            json={
                                "model": MODEL,
                                "messages": planner_messages,
                                "stream": False
                            },
                            timeout=600
                        )

                        response.raise_for_status()
                        plan_text = response.json().get(
                            "message", {}
                        ).get("content", "")

                    steps = [
                        line.strip().lstrip("0123456789.-) ")
                        for line in plan_text.splitlines()
                        if line.strip()
                    ]

                    if steps:
                        create_plan(goal, steps)
                        st.success("AI plan created successfully!")
                        st.rerun()
                    else:
                        st.error("AI returned an empty plan.")

                except Exception as error:
                    st.error(f"Planner error: {error}")

    tasks = load_tasks()
    progress = get_progress()

    if tasks:
        st.divider()
        st.write("### Task Progress")
        st.progress(progress["percentage"] / 100)

        st.write(
            f"Completed: {progress['completed']} / {progress['total']}"
        )

        for task in tasks:
            st.write(f"**Step {task['id']}:** {task['step']}")
            st.caption(f"Status: {task['status']}")

            if task["status"] != "completed":
                if st.button(
                    f"Complete Step {task['id']}",
                    key=f"planner_complete_{task['id']}"
                ):
                    update_step(
                        task["id"],
                        "completed",
                        "Completed by user."
                    )
                    st.rerun()


elif mode == "Daily Task Planner":

    st.subheader("📅 Daily Task Planner")

    tasks = st.text_area(
        "Enter your tasks",
        placeholder="Example: Study Python, prepare interview..."
    )

    hours = st.number_input(
        "Available hours",
        min_value=1,
        max_value=24,
        value=5
    )

    commitments = st.text_input(
        "Fixed commitments",
        placeholder="Example: University from 9 AM to 2 PM"
    )

    if st.button("Create My Schedule", type="primary"):

        if tasks.strip():

            prompt = f"""
            Create a practical daily schedule.

            My tasks: {tasks}
            Available hours: {hours}
            Fixed commitments: {commitments}

            Requirements:
            1. Arrange tasks by priority.
            2. Give start and end times where possible.
            3. Include short breaks.
            4. Keep the plan realistic.
            5. Show a final checklist.
            6. Keep your answer concise.
            """

            with st.spinner("Creating your daily plan..."):

                answer = process_prompt(prompt)

            st.success("Your daily plan is ready!")

            st.markdown(answer)

        else:

            st.warning(
                "Please enter at least one task."
            )
