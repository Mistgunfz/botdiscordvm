
# Class Pot — Discord Bot

A Discord slash-command bot to manage your class pot (penalties/fines).

## Features
- Predefined rules + custom charges
- Non-monetary penalty (coffee/chocolate for unlocked PC)
- Per-student balances, leaderboard, CSV export
- Undo last actions (admins only)
- Persistent data (JSON) + editable students list file

## Setup

1) Install Python 3.10+ and dependencies:
```
pip install -U discord.py python-dotenv
```

2) Create your Discord application + bot at https://discord.com/developers/applications
   - Add a Bot, copy the token
   - Turn on **MESSAGE CONTENT INTENT** not required here (we only use slash cmds)
   - Invite the bot to your server with `applications.commands` scope

3) Configure your environment:
- Copy `.env.example` to `.env` and set `DISCORD_TOKEN=...`
- Optionally set `GUILD_ID` to your server ID for faster /sync

4) Run:
```
python3 discord_class_pot_bot.py
```

Data files are created in the `data/` folder:
- `class_pot_data.json`
- `students.txt` (edit this file to set the official names list)
- `class_pot_log.csv` (exported via /export)

## Commands
- `/rules` — show available rules
- `/students` — list all students
- `/add student:<name> rule_key:<key> note:<optional>` — add a predefined penalty
- `/custom student:<name> label:<text> amount:<euros or 0 for non-monetary> note:<optional>`
- `/lockpc student:<name> note:<optional>` — non-monetary coffee/chocolate
- `/balance [student:<name>]` — show balance for someone (or yourself if your display name contains the student name)
- `/leaderboard` — ranking + total
- `/undo [n]` — undo last n actions (admins only)
- `/export` — export CSV of the log
- `/setstudents raw:"Alexis, Louis, ..."` — update the official list (admins only)
