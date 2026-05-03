import os
import re
import asyncio
import discord
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_BOT_TOKEN")

# ---------------- RANK SYSTEM ----------------
RANK_META = {
    "grandmaster": {"emoji": "👑", "short": "GRDM", "label": "Grandmaster"},
    "master": {"emoji": "😈", "short": "MS", "label": "Master"},
    "diamond": {"emoji": "🔱", "short": "DM", "label": "Diamond"},
    "platinum": {"emoji": "⚜️", "short": "PL", "label": "Platinum"},
    "gold": {"emoji": "🌟", "short": "GL", "label": "Gold"},
}

RANK_SYNONYMS = {
    "grandmaster": ["grandmaster", "gm", "grdm"],
    "master": ["master", "ms"],
    "diamond": ["diamond", "dm"],
    "platinum": ["platinum", "plat", "pl"],
    "gold": ["gold", "gl"],
}

TIER_MAP = {
    "iii": "III", "3": "III",
    "ii": "II", "2": "II",
    "i": "I", "1": "I",
}

UNRANKED_WORDS = ["unranked", "no rank", "rankless"]

# ---------------- HELPERS ----------------
def make_tag(rank, tier):
    m = RANK_META[rank]
    return f"{m['emoji']}{m['short']} {tier}"

def strip_tag(name):
    return re.sub(r"^[^\w]*\w+\s*(I{1,3})\s*", "", name).strip()

# ---------------- PARSER ----------------
def parse_rank_header(line):
    line = line.lower()

    if any(x in line for x in UNRANKED_WORDS):
        return ("unranked", "")

    for rank, synonyms in RANK_SYNONYMS.items():
        for s in synonyms:
            if s in line:
                for t in TIER_MAP:
                    if t in line:
                        return (rank, TIER_MAP[t])
    return None

def parse_users(line):
    parts = re.split(r"[•,|\-]| and ", line)
    users = []

    for p in parts:
        p = p.strip()
        if not p:
            continue
        p = re.sub(r"\(.*?\)", "", p)
        p = p.lstrip("@").strip()
        if p:
            users.append(p)

    return users

def parse_leaderboard(text):
    ranked = {}
    unranked = []
    current = None

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue

        header = parse_rank_header(line)
        if header:
            current = header
            if current[0] != "unranked":
                ranked.setdefault(current, [])
            continue

        if not current:
            continue

        users = parse_users(line)

        if current[0] == "unranked":
            unranked.extend(users)
        else:
            ranked[current].extend(users)

    return ranked, unranked

# ---------------- MEMBER FIND ----------------
def find_member(guild, identifier):
    identifier = identifier.lower().strip()

    # mention
    m = re.search(r"<@!?(\d+)>", identifier)
    if m:
        return guild.get_member(int(m.group(1)))

    # exact match
    for mem in guild.members:
        if mem.name.lower() == identifier:
            return mem
        if mem.display_name.lower() == identifier:
            return mem
        if strip_tag(mem.display_name).lower() == identifier:
            return mem

    # partial match
    for mem in guild.members:
        if identifier in mem.name.lower() or identifier in mem.display_name.lower():
            return mem

    return None

# ---------------- BOT ----------------
intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    await bot.tree.sync()

# ---------------- MODAL ----------------
class LeaderboardModal(discord.ui.Modal, title="Post Leaderboard"):
    raw = discord.ui.TextInput(
        label="Paste leaderboard",
        style=discord.TextStyle.paragraph
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()
        guild = interaction.guild

        ranked, unranked = parse_leaderboard(str(self.raw))

        embed = discord.Embed(title="Clan Leaderboard", color=0x2b2d31)

        # ---- EMBED ----
        for (rank, tier), users in ranked.items():
            tag = make_tag(rank, tier)
            lines = []

            for u in users:
                mem = find_member(guild, u)
                lines.append(mem.mention if mem else u)

            embed.add_field(name=tag, value="\n".join(lines) or "None", inline=False)

        await interaction.followup.send(embed=embed)

        # ---- NICKNAME UPDATE ----
        bot_member = guild.me

        for (rank, tier), users in ranked.items():
            tag = make_tag(rank, tier)

            for u in users:
                mem = find_member(guild, u)
                if not mem:
                    continue

                if mem.top_role >= bot_member.top_role:
                    continue

                new_nick = f"{tag} {strip_tag(mem.display_name)}"

                try:
                    await mem.edit(nick=new_nick[:32])
                    await asyncio.sleep(0.3)
                except:
                    pass

        # ---- UNRANKED PING ----
        if unranked:
            mentions = []
            for u in unranked:
                mem = find_member(guild, u)
                if mem:
                    mentions.append(mem.mention)

            if mentions:
                await interaction.channel.send(
                    "⚠️ **GET YOUR RANK**:\n" + " ".join(mentions)
                )

# ---------------- COMMAND ----------------
@bot.tree.command(name="post")
async def post(interaction: discord.Interaction):
    await interaction.response.send_modal(LeaderboardModal())

# ---------------- RUN ----------------
bot.run(TOKEN)