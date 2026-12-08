"""
Bot Discord pour systèmes pluriels / personnes atteintes de TDI
(trouble dissociatif de l'identité).

- Commandes slash (/) uniquement, avec formulaires Discord (Modals) pour
  l'ajout et la modification d'un alter.
- Menu contextuel "Front actuel" accessible par clic droit sur le profil
  d'une personne (Applications > Front actuel) pour voir qui est au front.
- Tant qu'un alter est au front, les messages normaux de la personne sont
  supprimés et republiés via un webhook du salon avec le nom/avatar de
  l'alter.

Prérequis bot Discord :
- Intent "Message Content" activé (nécessaire pour le proxy des messages)
- Permission "Gérer les webhooks" + "Gérer les messages" sur les salons
- Le bot doit être invité avec le scope "applications.commands"
"""

import os
import logging

from dotenv import load_dotenv
import discord
from discord import app_commands
from discord.ext import commands

import db

load_dotenv()  # charge les variables depuis un fichier .env situé dans le dossier du projet

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("alter-bot")

TOKEN = os.getenv("DISCORD_TOKEN")

intents = discord.Intents.default()
intents.message_content = True
intents.messages = True

bot = commands.Bot(command_prefix="!", intents=intents)

_webhook_cache: dict[int, discord.Webhook] = {}
WEBHOOK_NAME = "AlterProxy"


async def get_or_create_webhook(channel: discord.abc.Messageable) -> discord.Webhook | None:
    base_channel = channel
    if isinstance(channel, discord.Thread):
        base_channel = channel.parent

    if base_channel is None or not isinstance(base_channel, discord.TextChannel):
        return None

    if base_channel.id in _webhook_cache:
        return _webhook_cache[base_channel.id]

    try:
        existing = await base_channel.webhooks()
        webhook = discord.utils.get(existing, name=WEBHOOK_NAME)
        if webhook is None:
            webhook = await base_channel.create_webhook(name=WEBHOOK_NAME)
    except discord.Forbidden:
        log.warning("Permission 'Gérer les webhooks' manquante sur #%s", base_channel.name)
        return None

    _webhook_cache[base_channel.id] = webhook
    return webhook


@bot.event
async def on_ready():
    try:
        # Nettoyage : supprime d'éventuelles anciennes commandes enregistrées au
        # niveau d'un serveur précis (résidu d'un sync ciblé fait précédemment),
        # qui sinon s'affichent en double à côté des commandes globales.
        for guild in bot.guilds:
            bot.tree.clear_commands(guild=guild)
            await bot.tree.sync(guild=guild)

        # Sync global uniquement : les commandes utilisables en MP (allowed_contexts
        # dms=True) doivent être synchronisées globalement pour apparaître hors serveur.
        # Synchroniser en plus sur un serveur précis créerait des doublons de commandes
        # pour ce serveur, donc on ne fait qu'un seul sync, global.
        # Propagation généralement rapide (quelques minutes), rarement jusqu'à 1h.
        synced = await bot.tree.sync()
        log.info("Commandes synchronisées globalement (%d commandes)", len(synced))
    except Exception:
        log.exception("Échec de synchronisation des commandes slash")
    assert bot.user is not None
    log.info("Connecté en tant que %s (id=%s)", bot.user, bot.user.id)


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot or message.guild is None:
        return

    front_name = db.get_front(str(message.author.id))
    if not front_name:
        return

    alter = db.get_alter(str(message.author.id), front_name)
    if not alter:
        db.clear_front(str(message.author.id))
        return

    webhook = await get_or_create_webhook(message.channel)
    if webhook is None:
        return

    files = [await att.to_file() for att in message.attachments]

    kwargs = dict(
        content=message.content or None,
        username=alter["name"],
        avatar_url=alter["avatar_url"] or None,
        files=files,
        allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True),
    )
    if isinstance(message.channel, discord.Thread):
        kwargs["thread"] = message.channel # type: ignore

    try:
        await webhook.send(**kwargs) # type: ignore
        await message.delete()
    except discord.Forbidden:
        log.warning("Impossible de proxier / supprimer le message de %s", message.author)


# ---------------------------------------------------------------------------
# Autocomplétion (noms d'alters de l'utilisateur qui tape la commande)
# ---------------------------------------------------------------------------

async def alter_name_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    names = db.get_alter_names(str(interaction.user.id), current)
    return [app_commands.Choice(name=n, value=n) for n in names][:25]


async def switch_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    choices = await alter_name_autocomplete(interaction, current)
    if "out".startswith(current.lower()):
        choices = [app_commands.Choice(name="out (retirer le front)", value="out")] + choices
    return choices[:25]


# ---------------------------------------------------------------------------
# Formulaires (Modals)
# ---------------------------------------------------------------------------

class AlterAddModal(discord.ui.Modal, title="Nouvel alter"):
    name = discord.ui.TextInput(label="Nom", placeholder="Ex : Alex", max_length=80)
    avatar_url = discord.ui.TextInput(
        label="URL de l'avatar (optionnel)", required=False, placeholder="https://...",
    )
    description = discord.ui.TextInput(
        label="Description (optionnel)", required=False, style=discord.TextStyle.paragraph, max_length=1000,
    )
    color = discord.ui.TextInput(label="Couleur (optionnel)", required=False, placeholder="#RRGGBB")

    async def on_submit(self, interaction: discord.Interaction):
        ok = db.add_alter(
            str(interaction.user.id),
            self.name.value.strip(),
            self.avatar_url.value.strip() or None,
            self.description.value.strip() or None,
            self.color.value.strip() or None,
        )
        if not ok:
            await interaction.response.send_message(
                f"❌ Tu as déjà un alter nommé **{self.name.value}**.", ephemeral=True
            )
            return
        await interaction.response.send_message(f"✅ Alter **{self.name.value}** enregistré.", ephemeral=True)


class AlterEditModal(discord.ui.Modal, title="Modifier un alter"):
    def __init__(self, original_name: str, current: "sqlite_row"): # type: ignore
        super().__init__()
        self.original_name = original_name
        self.name = discord.ui.TextInput(label="Nom", default=current["name"], max_length=80)
        self.avatar_url = discord.ui.TextInput(
            label="URL de l'avatar", required=False, default=current["avatar_url"] or "",
        )
        self.description = discord.ui.TextInput(
            label="Description", required=False, style=discord.TextStyle.paragraph,
            default=current["description"] or "", max_length=1000,
        )
        self.color = discord.ui.TextInput(label="Couleur", required=False, default=current["color"] or "")
        for item in (self.name, self.avatar_url, self.description, self.color):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        user_id = str(interaction.user.id)
        if self.name.value.strip() != self.original_name:
            db.update_alter(user_id, self.original_name, "name", self.name.value.strip())
        current_name = self.name.value.strip()
        db.update_alter(user_id, current_name, "avatar_url", self.avatar_url.value.strip() or None) # type: ignore
        db.update_alter(user_id, current_name, "description", self.description.value.strip() or None) # type: ignore
        db.update_alter(user_id, current_name, "color", self.color.value.strip() or None) # type: ignore
        await interaction.response.send_message(f"✅ **{current_name}** mis à jour.", ephemeral=True)


# ---------------------------------------------------------------------------
# Groupe de commandes /alter
# ---------------------------------------------------------------------------

alter_group = app_commands.Group(name="alter", description="Gérer tes alters")


@alter_group.command(name="add", description="Enregistrer un nouvel alter via un formulaire")
async def alter_add(interaction: discord.Interaction):
    await interaction.response.send_modal(AlterAddModal())


@alter_group.command(name="edit", description="Modifier un alter existant via un formulaire")
@app_commands.describe(nom="L'alter à modifier")
@app_commands.autocomplete(nom=alter_name_autocomplete)
async def alter_edit(interaction: discord.Interaction, nom: str):
    current = db.get_alter(str(interaction.user.id), nom)
    if not current:
        await interaction.response.send_message(f"❌ Alter **{nom}** introuvable.", ephemeral=True)
        return
    await interaction.response.send_modal(AlterEditModal(current["name"], current))


@alter_group.command(name="delete", description="Supprimer un alter")
@app_commands.describe(nom="L'alter à supprimer")
@app_commands.autocomplete(nom=alter_name_autocomplete)
async def alter_delete(interaction: discord.Interaction, nom: str):
    ok = db.delete_alter(str(interaction.user.id), nom)
    if not ok:
        await interaction.response.send_message(f"❌ Alter **{nom}** introuvable.", ephemeral=True)
        return
    if (db.get_front(str(interaction.user.id)) or "").lower() == nom.lower():
        db.clear_front(str(interaction.user.id))
    await interaction.response.send_message(f"🗑️ Alter **{nom}** supprimé.", ephemeral=True)


@alter_group.command(name="list", description="Lister tes alters")
@app_commands.describe(public="Rendre la réponse visible par le salon (par défaut : privé)")
async def alter_list(interaction: discord.Interaction, public: bool = False):
    alters = db.get_alters(str(interaction.user.id))
    if not alters:
        await interaction.response.send_message(
            "Tu n'as encore aucun alter enregistré. Utilise `/alter add`.", ephemeral=True
        )
        return

    front = db.get_front(str(interaction.user.id))
    embed = discord.Embed(title=f"Alters de {interaction.user.display_name}", color=discord.Color.blurple())
    for a in alters:
        marker = " 🟢 (au front)" if front and front.lower() == a["name"].lower() else ""
        embed.add_field(name=a["name"] + marker, value=a["description"] or "—", inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=not public)


@alter_group.command(name="info", description="Voir les détails d'un alter")
@app_commands.describe(nom="L'alter à consulter", public="Rendre la réponse visible par le salon")
@app_commands.autocomplete(nom=alter_name_autocomplete)
async def alter_info(interaction: discord.Interaction, nom: str, public: bool = False):
    a = db.get_alter(str(interaction.user.id), nom)
    if not a:
        await interaction.response.send_message(f"❌ Alter **{nom}** introuvable.", ephemeral=True)
        return
    embed = discord.Embed(title=a["name"], description=a["description"] or "Aucune description",
                           color=discord.Color.blurple())
    if a["avatar_url"]:
        embed.set_thumbnail(url=a["avatar_url"])
    await interaction.response.send_message(embed=embed, ephemeral=not public)


bot.tree.add_command(alter_group)


# ---------------------------------------------------------------------------
# /switch et /front
# ---------------------------------------------------------------------------

@bot.tree.command(name="switch", description="Définir qui est au front (ou 'out' pour retirer le front)")
@app_commands.describe(nom="L'alter à mettre au front, ou 'out'")
@app_commands.autocomplete(nom=switch_autocomplete)
async def switch(interaction: discord.Interaction, nom: str):
    if nom.lower() == "out":
        db.clear_front(str(interaction.user.id))
        await interaction.response.send_message("🚪 Front retiré. Les messages ne seront plus proxiés.")
        return

    a = db.get_alter(str(interaction.user.id), nom)
    if not a:
        await interaction.response.send_message(
            f"❌ Alter **{nom}** introuvable. Utilise `/alter add` pour l'enregistrer d'abord.", ephemeral=True
        )
        return

    db.set_front(str(interaction.user.id), a["name"])
    await interaction.response.send_message(f"🔀 **{a['name']}** est maintenant au front.")


@bot.tree.command(name="front", description="Voir qui est actuellement au front (toi-même)")
async def front(interaction: discord.Interaction):
    name = db.get_front(str(interaction.user.id))
    if not name:
        await interaction.response.send_message("Personne n'est actuellement au front.")
        return
    await interaction.response.send_message(f"Actuellement au front : **{name}**")


def parse_alter_color(value: str | None) -> discord.Color:
    """Convertit la couleur enregistrée pour un alter (ex: '#F3562A' ou 'F3562A')
    en discord.Color. Retourne une couleur par défaut si absente ou invalide."""
    if not value:
        return discord.Color.blurple()
    try:
        return discord.Color(int(value.strip().lstrip("#"), 16))
    except ValueError:
        return discord.Color.blurple()


def build_alter_embed(alter, content: str) -> discord.Embed:
    embed = discord.Embed(description=content, color=parse_alter_color(alter["color"]))
    if alter["avatar_url"]:
        embed.set_author(name=alter["name"], icon_url=alter["avatar_url"])
    else:
        embed.set_author(name=alter["name"])
    embed.timestamp = discord.utils.utcnow()
    return embed


@bot.tree.command(name="talk", description="Envoyer un message stylisé au nom d'un alter (MP)")
@app_commands.describe(
    message="Le message à envoyer",
    nom="Alter à utiliser (par défaut : celui actuellement au front)",
)
@app_commands.autocomplete(nom=alter_name_autocomplete)
@app_commands.allowed_contexts(guilds=False, dms=True, private_channels=True)
@app_commands.allowed_installs(guilds=False, users=True)
async def talk(interaction: discord.Interaction, message: str, nom: str | None = None):
    alter_name = nom or db.get_front(str(interaction.user.id))
    if not alter_name:
        await interaction.response.send_message(
            "Aucun alter au front et aucun nom précisé. Utilise `/switch` d'abord, "
            "ou précise `nom:` directement dans cette commande.", ephemeral=True,
        )
        return

    alter = db.get_alter(str(interaction.user.id), alter_name)
    if not alter:
        await interaction.response.send_message(f"❌ Alter **{alter_name}** introuvable.", ephemeral=True)
        return

    embed = build_alter_embed(alter, message)
    await interaction.response.send_message(embed=embed)


# ---------------------------------------------------------------------------
# Menu contextuel profil : clic droit sur une personne > Applications > Front actuel
# ---------------------------------------------------------------------------

@bot.tree.context_menu(name="Front actuel")
async def front_context_menu(interaction: discord.Interaction, member: discord.Member):
    name = db.get_front(str(member.id))
    if not name:
        await interaction.response.send_message(
            f"Personne n'est actuellement au front pour **{member.display_name}**.", ephemeral=True
        )
        return

    alter = db.get_alter(str(member.id), name)
    embed = discord.Embed(
        title=f"Front actuel de {member.display_name}",
        description=f"**{name}**" + (f"\n{alter['description']}" if alter and alter["description"] else ""),
        color=discord.Color.green(),
    )
    if alter and alter["avatar_url"]:
        embed.set_thumbnail(url=alter["avatar_url"])
    # Réponse privée (visible seulement par la personne qui a fait la demande) :
    # la personne consultée peut préférer ne pas exposer son front à tout le salon.
    await interaction.response.send_message(embed=embed, ephemeral=True)


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("Erreur : définis la variable d'environnement DISCORD_TOKEN avant de lancer le bot.")
    db.init_db()  # créer la table avant toute connexion, pour éviter une course avec les premières interactions
    bot.run(TOKEN)