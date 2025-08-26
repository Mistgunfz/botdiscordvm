
# discord_class_pot_bot.py
# ------------------------
# Discord bot (slash commands) to manage a class "pot" (penalties/fines).
# Requires: discord.py 2.x and python-dotenv
#
# Setup:
# 1) Copy .env.example to .env and fill DISCORD_TOKEN and (optionally) GUILD_ID
# 2) pip install -U discord.py python-dotenv
# 3) python3 discord_class_pot_bot.py
#
# Notes:
# - Data persisted in data/class_pot_data.json
# - Students list in data/students.txt (editable)
# - Exports CSV to data/class_pot_log.csv
# - Only members with "Manage Guild" permission can use /setstudents and /undo
# - Works best when student names match the agreed list (BTS SIO class names)

import os
import csv
import json
from dataclasses import dataclass, asdict
from typing import Optional, Dict, List
from datetime import datetime
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

APP_NAME = "ClassPotBot"
DATA_DIR = Path("data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATA_FILE = DATA_DIR / "class_pot_data.json"
CSV_FILE = DATA_DIR / "class_pot_log.csv"
STUDENTS_FILE = DATA_DIR / "students.txt"

DEFAULT_STUDENTS = [
    "Alexis",
    "Louis",
    "Valentin",
    "Diwen",
    "Quentin",
    "Alicia",
    "Luc",
    "Ryan",
    "Léandre",
    "Julien",
    "Nolan",
]

RULES = {
    "blague_flop": ("Blague foireuse / flop total", 1.0),
    "retard_<=5": ("Retard ≤ 5 min", 1.0),
    "retard_>5": ("Retard > 5 min", 2.0),
    "oubli_materiel": ("Oublier son matériel (stylos/PC/chargeur…)", 1.0),
    "tel_sonne": ("Téléphone qui sonne en plein cours", 1.0),
    "sieste_cours": ("S’endormir en cours", 2.0),
    "oubli_rendu": ("Oublier un rendu / devoir", 2.0),
    "oubli_password": ("Oublier un mot de passe / reset", 1.0),
    "vm_crash": ("Faire planter la VM / réseau de la salle", 3.0),
    "propos_inapro": ("Propos inapproprié", 0.5),
    "se_faire_pirater": ("Se faire pirater", 10.0),
    "pc_non_verrouille": ("Oublier de verrouiller son PC (café/chocolat)", None),  # non-monétaire
}

@dataclass
class Entry:
    ts: str
    student: str
    rule_key: Optional[str]
    label: str
    amount: Optional[float]  # None for non-monetary
    note: Optional[str] = None
    user_id: Optional[int] = None  # who triggered

@dataclass
class State:
    students: List[str]
    balances: Dict[str, float]
    log: List[Entry]

    @staticmethod
    def default() -> "State":
        students = load_students()
        return State(students=students, balances={s: 0.0 for s in students}, log=[])

def load_students() -> List[str]:
    if STUDENTS_FILE.exists():
        names = [line.strip() for line in STUDENTS_FILE.read_text(encoding="utf-8").splitlines()]
        names = [n for n in names if n]
        if names:
            return names
    # initialize with default
    STUDENTS_FILE.write_text("\n".join(DEFAULT_STUDENTS), encoding="utf-8")
    return list(DEFAULT_STUDENTS)

def load_state() -> State:
    if DATA_FILE.exists():
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        students = data.get("students") or load_students()
        balances_raw = data.get("balances", {})
        balances = {s: float(balances_raw.get(s, 0.0)) for s in students}
        log_items = []
        for e in data.get("log", []):
            log_items.append(Entry(
                ts=e["ts"],
                student=e["student"],
                rule_key=e.get("rule_key"),
                label=e["label"],
                amount=e.get("amount"),
                note=e.get("note"),
                user_id=e.get("user_id"),
            ))
        return State(students=students, balances=balances, log=log_items)
    return State.default()

def save_state(state: State) -> None:
    payload = {
        "students": state.students,
        "balances": state.balances,
        "log": [asdict(e) for e in state.log],
    }
    DATA_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

def add_entry(state: State, student: str, label: str, amount: Optional[float], rule_key: Optional[str], note: Optional[str], user_id: Optional[int]):
    if student not in state.balances:
        raise ValueError(f"Étudiant inconnu: {student}")
    entry = Entry(
        ts=datetime.now().isoformat(timespec="seconds"),
        student=student,
        rule_key=rule_key,
        label=label,
        amount=amount,
        note=note,
        user_id=user_id,
    )
    state.log.append(entry)
    if amount is not None:
        state.balances[student] = state.balances.get(student, 0.0) + float(amount)
    save_state(state)

def export_csv(state: State) -> Path:
    with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "student", "label", "amount_eur", "note", "rule_key", "discord_user_id"])
        for e in state.log:
            w.writerow([e.ts, e.student, e.label, ("" if e.amount is None else e.amount), e.note or "", e.rule_key or "", e.user_id or ""])
    return CSV_FILE

def require_manage_guild(interaction: discord.Interaction) -> bool:
    perms = interaction.user.guild_permissions
    return perms.manage_guild

# ----------------- Bot Setup -----------------

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
GUILD_ID = os.getenv("GUILD_ID", "").strip()  # optional for faster sync

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)  # prefix not used, we rely on slash commands
state = load_state()

# ------------- Slash Commands -------------

@bot.event
async def on_ready():
    try:
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            bot.tree.copy_global_to(guild=guild)
            await bot.tree.sync(guild=guild)
        else:
            await bot.tree.sync()
    except Exception as e:
        print("Slash command sync error:", e)
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    print("Ready.")

@bot.tree.command(description="Voir la liste des règles et montants")
async def rules(interaction: discord.Interaction):
    lines = []
    for k, (label, amount) in RULES.items():
        if amount is None:
            lines.append(f"• **{k}** — {label} → ☕ (non-monétaire)")
        else:
            lines.append(f"• **{k}** — {label} → **{amount:g} €**")
    await interaction.response.send_message("\n".join(lines), ephemeral=True)

@bot.tree.command(description="Lister les étudiants suivis par le bot")
async def students(interaction: discord.Interaction):
    await interaction.response.send_message("Étudiants: " + ", ".join(state.students), ephemeral=True)

@bot.tree.command(description="Ajouter une pénalité en choisissant une règle prédéfinie")
@app_commands.describe(student="Prénom (identique à la liste)", rule_key="Clé de la règle", note="Note optionnelle")
async def add(interaction: discord.Interaction, student: str, rule_key: str, note: Optional[str] = None):
    if rule_key not in RULES:
        await interaction.response.send_message("Règle inconnue. Utilise /rules pour voir la liste.", ephemeral=True)
        return
    label, amount = RULES[rule_key]
    try:
        add_entry(state, student, label, amount, rule_key, note, interaction.user.id)
    except ValueError as e:
        await interaction.response.send_message(str(e), ephemeral=True)
        return
    await interaction.response.send_message(f"Ajouté: **{student}** — {label} → {'☕' if amount is None else f'{amount:g} €'}")

@bot.tree.command(description="Ajouter une charge personnalisée (libellé + montant)")
@app_commands.describe(student="Prénom", label="Libellé", amount="Montant en euros (laisser 0 pour non-monétaire)", note="Note optionnelle")
async def custom(interaction: discord.Interaction, student: str, label: str, amount: float = 0.0, note: Optional[str] = None):
    amt = None if amount == 0 else float(amount)
    try:
        add_entry(state, student, label, amt, None, note, interaction.user.id)
    except ValueError as e:
        await interaction.response.send_message(str(e), ephemeral=True)
        return
    await interaction.response.send_message(f"Ajouté: **{student}** — {label} → {'☕' if amt is None else f'{amt:g} €'}")

@bot.tree.command(description="Pénalité non-monétaire pour PC non verrouillé (café/chocolat)")
@app_commands.describe(student="Prénom", note="Note optionnelle")
async def lockpc(interaction: discord.Interaction, student: str, note: Optional[str] = None):
    label, amount = RULES["pc_non_verrouille"]
    try:
        add_entry(state, student, label, amount, "pc_non_verrouille", note, interaction.user.id)
    except ValueError as e:
        await interaction.response.send_message(str(e), ephemeral=True)
        return
    await interaction.response.send_message(f"Ajouté: **{student}** — {label} → ☕")

@bot.tree.command(description="Voir son solde ou celui d'un étudiant")
@app_commands.describe(student="Prénom (optionnel)")
async def balance(interaction: discord.Interaction, student: Optional[str] = None):
    if student:
        if student not in state.balances:
            await interaction.response.send_message("Étudiant inconnu.", ephemeral=True)
            return
        await interaction.response.send_message(f"Solde de **{student}**: **{state.balances[student]:.2f} €**")
    else:
        # try to map discord display name to a student
        display = interaction.user.display_name
        key = None
        for s in state.students:
            if s.lower() in display.lower():
                key = s
                break
        if key and key in state.balances:
            await interaction.response.send_message(f"Solde de **{key}**: **{state.balances[key]:.2f} €**")
        else:
            await interaction.response.send_message("Précise un prénom avec /balance student:")

@bot.tree.command(description="Classement des soldes (du + élevé au + faible)")
async def leaderboard(interaction: discord.Interaction):
    ranking = sorted(state.balances.items(), key=lambda kv: kv[1], reverse=True)
    lines = [f"**{i+1}. {name}** — {amount:.2f} €" for i, (name, amount) in enumerate(ranking)]
    total = sum(state.balances.values())
    lines.append(f"\n**Total classe:** {total:.2f} €")
    await interaction.response.send_message("\n".join(lines))

@bot.tree.command(description="Annuler les dernières actions (admins uniquement)")
@app_commands.describe(n="Nombre d'actions à annuler (défaut 1)")
async def undo(interaction: discord.Interaction, n: int = 1):
    if not require_manage_guild(interaction):
        await interaction.response.send_message("Réservé aux admins (Manage Guild).", ephemeral=True)
        return
    if n <= 0:
        await interaction.response.send_message("n doit être > 0.", ephemeral=True)
        return
    undone = 0
    while n > 0 and state.log:
        last = state.log.pop()
        if last.amount is not None and last.student in state.balances:
            state.balances[last.student] -= float(last.amount)
        undone += 1
        n -= 1
    save_state(state)
    await interaction.response.send_message(f"Annulé **{undone}** action(s).")

@bot.tree.command(description="Exporter le journal en CSV")
async def export(interaction: discord.Interaction):
    path = export_csv(state)
    await interaction.response.send_message(file=discord.File(str(path), filename="class_pot_log.csv"))

@bot.tree.command(description="Définir la liste des étudiants (admins)")
@app_commands.describe(raw="Liste séparée par des virgules, ex: 'Alexis, Louis, ...'")
async def setstudents(interaction: discord.Interaction, raw: str):
    if not require_manage_guild(interaction):
        await interaction.response.send_message("Réservé aux admins (Manage Guild).", ephemeral=True)
        return
    names = [x.strip() for x in raw.split(",") if x.strip()]
    if not names:
        await interaction.response.send_message("Liste vide.", ephemeral=True)
        return
    # Rebuild balances
    new_balances = {n: 0.0 for n in names}
    # carry over amounts for same names
    for n in names:
        if n in state.balances:
            new_balances[n] = state.balances[n]
    state.students = names
    state.balances = new_balances
    STUDENTS_FILE.write_text("\n".join(names), encoding="utf-8")
    save_state(state)
    await interaction.response.send_message("Étudiants mis à jour: " + ", ".join(names))

def main():
    if not TOKEN:
        print("ERROR: DISCORD_TOKEN is missing. Create a .env with DISCORD_TOKEN=your_token")
        return
    bot.run(TOKEN)

if __name__ == "__main__":
    main()
