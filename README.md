# Personal AI Assistant

A local AI-powered personal assistant built with Python, Streamlit, Ollama and Qwen2.5.

## Features

- AI Chat
- SQLite Chat History
- Personal Memory System
- Calculator Tool
- AI Tool Calling
- Internet Search
- File Reading (TXT, PDF, DOCX)
- Email and Message Generator
- Daily Task Planner
- AI Agent Planner
- Task Progress Tracking

## Requirements

- Python 3.10 or newer
- Ollama
- Qwen2.5:3b model

## Installation

1. Clone or download this project.
2. Open the project folder in PowerShell.
3. Create a virtual environment:

   python -m venv venv

4. Activate it:

   .\venv\Scripts\Activate.ps1

5. Install dependencies:

   pip install -r requirements.txt

6. Install and start Ollama.
7. Download the model:

   ollama pull qwen2.5:3b

## Run the Application

Start the Streamlit application:

   streamlit run app.py

Open the local URL displayed in the terminal.

## Project Structure

- app.py: Main Streamlit application
- main.py: Main Python entry point
- memory.py: Memory and chat history management
- tools.py: AI tools and tool execution
- agent_planner.py: Agent task planning and progress
- assistant_memory.db: Local SQLite database
- agent_tasks.json: Agent planner task data

## Important Notes

- Ollama must be running locally.
- The Qwen2.5:3b model must be downloaded.
- Memory and planner data are stored locally.
- Never commit API keys, passwords or private credentials.

## Version

Personal AI Assistant - Version 1.0
