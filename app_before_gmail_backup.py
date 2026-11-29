
import streamlit as st
import requests
import json
import os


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
        "Email & Message Generator",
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
