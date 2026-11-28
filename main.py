
import requests
from memory import initialize_memory, save_message, get_history

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen3:4b"

SYSTEM_PROMPT = """
You are My Smart AI Assistant.
Help with questions, planning, emails and messages.
Use simple language.
Never claim that you sent an email or message.
Give concise, useful answers.
"""

# Create database and load previous conversations
initialize_memory()

messages = [{"role": "system", "content": SYSTEM_PROMPT}]

for role, content in get_history(limit=20):
    messages.append({"role": role, "content": content})


def ask_ai(prompt):
    messages.append({"role": "user", "content": prompt})

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "messages": messages,
                "stream": False,
                "options": {
                    "num_predict": 500,
                    "num_ctx": 4096,
                    "temperature": 0.7
                }
            },
            timeout=600
        )

        response.raise_for_status()

        data = response.json()
        answer = data.get("message", {}).get("content", "").strip()

        if not answer:
            messages.pop()
            return "AI returned an empty response. Please try again."

        messages.append({
            "role": "assistant",
            "content": answer
        })

        # Save both messages permanently
        save_message("user", prompt)
        save_message("assistant", answer)

        return answer

    except requests.exceptions.RequestException as error:
        messages.pop()
        return f"Connection error: {error}"


def email_generator():
    print("\n--- EMAIL & MESSAGE GENERATOR ---")
    print("1. Professional Email")
    print("2. Job Application")
    print("3. Leave Application")
    print("4. WhatsApp Message")
    print("5. Custom Message")

    choice = input("Select option (1-5): ")
    purpose = input("What is the purpose? ")
    details = input("Enter important details: ")
    tone = input("Tone (formal/friendly/professional): ")

    prompt = f"""
    Write a complete message draft.
    Type: {choice}
    Purpose: {purpose}
    Details: {details}
    Tone: {tone}
    Only prepare the draft. Do not send it.
    Keep it clear and professional.
    """

    print("\nGenerating your draft...\n")
    print(ask_ai(prompt))


def daily_planner():
    print("\n--- DAILY TASK PLANNER ---")

    tasks = input("Enter your tasks for today: ")
    hours = input("How many hours are available? ")
    commitments = input("Any fixed commitments? ")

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

    print("\nCreating your daily plan...\n")
    print(ask_ai(prompt))


def main():
    print("=" * 45)
    print("       MY SMART AI ASSISTANT")
    print("=" * 45)

    print(f"\nLoaded {len(get_history(limit=20))} previous messages from memory.")

    while True:
        print("\n1. Chat with AI")
        print("2. Email & Message Generator")
        print("3. Daily Task Planner")
        print("4. Exit")

        option = input("\nChoose option: ").strip()

        if option == "1":
            question = input("\nYou: ").strip()

            if question:
                print("\nAssistant:", ask_ai(question))

        elif option == "2":
            email_generator()

        elif option == "3":
            daily_planner()

        elif option == "4":
            print("Goodbye!")
            break

        else:
            print("Invalid option. Choose 1, 2, 3 or 4.")


if __name__ == "__main__":
    main()
