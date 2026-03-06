# TicketmasterScrapping_EventNews
Automated event retrieval from Ticketmaster using API scraping


# 🎵 Event Tracker Bot

Bot Discord qui surveille les nouveaux concerts Ticketmaster pour une liste d'artistes et envoie des notifications automatiques via webhook.

---

## ⚙️ Prérequis

- **Python 3.10+** — `pip install discord.py pymysql requests`
- **MySQL 8.0+** — base `event_management` créée via `event_management.sql`
- **Clé API Ticketmaster** — [developer.ticketmaster.com](https://developer.ticketmaster.com)
- **Bot Discord** — token récupéré sur [discord.com/developers](https://discord.com/developers/applications)
- **Webhook(s) Discord** — Paramètres canal > Intégrations > Webhooks

---

## 🔧 Configuration

Renseigner les variables en haut de `bot.py` :

```python
API_KEY               = ""   # Clé API Ticketmaster
DISCORD_BOT_TOKEN     = ""   # Token du bot Discord
DISCORD_WEBHOOK_URL   = ""   # Webhook canal 1
DISCORD_WEBHOOK_URL_2 = ""   # Webhook canal 2 (optionnel)

MYSQL_CONFIG = {
    "host":     "localhost",
    "port":     3306,
    "user":     "",
    "password": "",
    "database": "event_management",
    "charset":  "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor
}
```

---

## 🚀 Lancement

```bash
# 1. Créer la base de données
mysql -u root -p < event_management.sql

# 2. Lancer le bot
python bot.py
```

---

## 🗄️ Structure BDD

| Table | Rôle |
|---|---|
| `artist` | Référentiel des artistes suivis |
| `event` | Événements bruts complets |
| `ods_event` | Archive JSON brut de l'API (vidée à chaque run) |
| `dw_event` | Événements uniques pour reporting (jamais vidée) |
| `event_on_website` | Comptage d'événements par site (non utilisée dans le bot) |

---

## 🔄 Fonctionnement

Pour chaque artiste, le pipeline applique 3 filtres successifs :

```
API Ticketmaster (22 pays)
  → filter_events_by_exact_artist()   # Artiste exact uniquement
  → filter_events_exclude_keywords()  # Retire VIP, tributes, packages...
  → filter_events_exclude_resale()    # Retire les IDs commençant par z7r (AXS)
```

Ensuite les événements sont stockés dans `event`, `ods_event` et `dw_event`.  
Une notification Discord est envoyée **uniquement** pour les nouveaux événements absents de `dw_event`.

La recherche se lance automatiquement **2× par jour** (8h et 14h UTC).

---

## 💬 Commandes Discord

| Commande | Description |
|---|---|
| `/search [webhook_flag]` | Lance la recherche pour tous les artistes |
| `/search_artist <name>` | Lance la recherche pour un seul artiste |
| `/add_artist <name>` | Ajoute un artiste à suivre |
| `/remove_artist <name>` | Supprime un artiste |
| `/list_artists` | Liste tous les artistes suivis |
| `/list_events <name>` | Liste les événements d'un artiste |
| `/remove_events <name>` | Supprime les événements DW d'un artiste |
| `/map "<name>" YYYY-MM-DD` | Affiche le plan de salle d'un événement |

> `webhook_flag` : `1` = notifications actives (défaut), `0` = silencieux

---

## ⚠️ Limites

- API Ticketmaster gratuite : **5 000 requêtes/jour** (22 pays × N artistes)
- Les horaires planifiés sont en **UTC**
- `/search_artist` tronque aussi `ods_event`