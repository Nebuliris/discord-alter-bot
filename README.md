# Bot Discord — Système d'alters (TDI / pluriel)

Bot inspiré de PluralKit, entièrement en commandes slash (`/`) et formulaires
Discord (Modals) pour l'ajout/modification d'alters. Un menu contextuel sur
le profil des personnes permet de voir qui est au front.

## Installation

```bash
python -m venv venv
source venv/bin/activate  # Windows : venv\Scripts\activate
pip install -r requirements.txt
```

## Configuration

1. Crée une application sur https://discord.com/developers/applications
2. Onglet **Bot** → active l'intent **MESSAGE CONTENT INTENT** (nécessaire pour proxier les messages)
3. Invite le bot avec les scopes `bot` **et** `applications.commands`, et au minimum les permissions :
   - Gérer les webhooks (Manage Webhooks)
   - Gérer les messages (Manage Messages)
   - Envoyer des messages / Joindre des fichiers
   - Utiliser les commandes d'application
4. Copie `.env.example` en `.env` et complète-le :

```bash
copy .env.example .env    # Windows
cp .env.example .env      # macOS / Linux
```

```env
DISCORD_TOKEN=ton_token_ici
# Optionnel : ID d'un serveur pour synchroniser les commandes instantanément
# pendant les tests (sans ça, la synchro globale peut prendre jusqu'à 1h)
GUILD_ID=123456789012345678
```

Le fichier `.env` est chargé automatiquement par le bot (via `python-dotenv`)
et ne doit **jamais** être partagé ou versionné (il est déjà dans
`.gitignore`).

5. Lance le bot :

```bash
python bot.py
```

La base SQLite (`alters.db`) est créée automatiquement au premier lancement.

## Commandes slash

| Commande | Description |
|---|---|
| `/alter add` | Ouvre un **formulaire** (nom, avatar, description, couleur) pour créer un alter |
| `/alter edit nom:<...>` | Ouvre un **formulaire pré-rempli** pour modifier un alter existant |
| `/alter delete nom:<...>` | Supprime un alter |
| `/alter list [public]` | Liste tes alters (privé par défaut, `public:True` pour l'afficher dans le salon) |
| `/alter info nom:<...> [public]` | Détails d'un alter |
| `/switch nom:<...>` | Met cet alter au front (ou `out` pour retirer le front) |
| `/front` | Affiche qui est actuellement au front, pour toi-même |

Les champs `nom` proposent une **autocomplétion** avec tes propres alters.

## Menu contextuel « Front actuel »

Clic droit (ou appui long sur mobile) sur le **profil ou le message** d'une
personne → **Applications** → **Front actuel**.

Cela affiche qui est actuellement au front pour cette personne, sans avoir à
taper de commande. La réponse est **privée** (visible seulement par la
personne qui consulte) par défaut, pour ne pas exposer publiquement cette
information dans le salon — si tu préfères que ce soit visible par tout le
monde, retire `ephemeral=True` dans `front_context_menu` (fonction dans
`bot.py`).

## Fonctionnement du proxy

Tant qu'un alter est au front (`/switch nom`) :
- chaque message envoyé dans un salon texte est supprimé ;
- il est republié via un webhook, avec le pseudo et l'avatar de l'alter ;
- les pièces jointes sont conservées.

Le front est **par utilisateur**, pas par salon : il s'applique sur tous les
serveurs où le bot est présent, jusqu'à `/switch out`.

## Notes de confidentialité

Toutes les données (alters, avatars, descriptions, front actuel) sont
stockées localement dans `alters.db`, sur la machine qui héberge le bot —
rien n'est envoyé ailleurs. Les commandes de gestion (`add`, `edit`,
`delete`) et le menu contextuel répondent en privé par défaut ; pense à
sécuriser l'accès au fichier `alters.db` si plusieurs personnes utilisent le
bot.

## Licence

Ce projet est distribué sous licence MIT — voir le fichier [LICENSE](LICENSE).
