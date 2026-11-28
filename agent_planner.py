import json
from pathlib import Path
from datetime import datetime


TASK_FILE = Path("agent_tasks.json")


def save_tasks(tasks):
    data = {
        "updated_at": datetime.now().isoformat(),
        "tasks": tasks
    }

    TASK_FILE.write_text(
        json.dumps(data, indent=4),
        encoding="utf-8"
    )


def load_tasks():
    if not TASK_FILE.exists():
        return []

    try:
        data = json.loads(TASK_FILE.read_text(encoding="utf-8"))
        return data.get("tasks", [])
    except Exception:
        return []


def create_plan(goal, steps):
    if not goal.strip():
        raise ValueError("Goal cannot be empty.")

    if not isinstance(steps, list) or not steps:
        raise ValueError("At least one step is required.")

    tasks = []

    for index, step in enumerate(steps, start=1):
        tasks.append({
            "id": index,
            "step": str(step),
            "status": "pending",
            "result": ""
        })

    save_tasks(tasks)
    return tasks


def update_step(step_id, status, result=""):
    allowed_statuses = ["pending", "in_progress", "completed", "failed"]

    if status not in allowed_statuses:
        raise ValueError("Invalid task status.")

    tasks = load_tasks()

    for task in tasks:
        if task["id"] == step_id:
            task["status"] = status
            task["result"] = str(result)
            save_tasks(tasks)
            return task

    raise ValueError("Task step not found.")


def get_progress():
    tasks = load_tasks()

    total = len(tasks)
    completed = sum(
        1 for task in tasks
        if task["status"] == "completed"
    )

    failed = sum(
        1 for task in tasks
        if task["status"] == "failed"
    )

    return {
        "total": total,
        "completed": completed,
        "failed": failed,
        "pending": total - completed - failed,
        "percentage": round(completed / total * 100) if total else 0
    }


if __name__ == "__main__":
    sample_steps = [
        "Understand the user goal",
        "Break the goal into smaller tasks",
        "Complete the first task",
        "Review the results"
    ]

    create_plan("Test AI Agent Planner", sample_steps)

    print("Task Planner Test")
    print("Tasks:", json.dumps(load_tasks(), indent=2))
    print("Progress:", get_progress())
