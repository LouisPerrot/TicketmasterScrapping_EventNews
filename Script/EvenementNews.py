#!/usr/bin/env python
# -*- coding: utf-8 -*-
import time
import json
import requests
import pymysql
import asyncio
import discord
import shlex
import urllib.parse
from discord import app_commands
from discord.ext import commands, tasks
from pymysql.cursors import DictCursor
from datetime import time as dtime

# --- Configuration ---
API_KEY = ""                   # Remplacez par votre clé API Ticketmaster
DISCORD_WEBHOOK_URL = ""       # URL du webhook Discord (canal principal)
DISCORD_WEBHOOK_URL_2 = ""     # URL du second webhook Discord
DISCORD_BOT_TOKEN = ""         # Token du bot Discord

# Configuration de la connexion MySQL
MYSQL_CONFIG = {
    "host": "",
    "port": 3306,
    "user": "",
    "password": "",
    "database": "",
    "charset": "utf8mb4",
    "cursorclass": pymysql.cursors.DictCursor
}

# Global variable to control webhook sending: 1 = send, 0 = suppress
SEND_WEBHOOK = 1

# --- List of country codes (ISO 3166-1 alpha-2) ---
COUNTRY_CODES = [
    "US", "CA", "GB", "IE", "AU", "NZ", "DK", "AT", "CH",
    "NO", "ES", "SE", "BE", "PL", "NL", "DE", "FI", "FR",
    "CZ", "IT", "MX", "AE"
]

# --- Keywords to exclude from event names ---
EXCLUDE_KEYWORDS = [
    "Box-seat", "VIP Packages", "VIP Upgrades", "VIP TICKET", "HOTEL PACK",
    "Business Seat Package", "(VIP+)", "(VIP)", "Premium Ticket", "Suite reservation",
    "Suite experience", "VIP Premium", "Ultimate Packages", "Tribute", "Platinum tickets",
    "Hotel Deals", "Logen-Seat", "Official Platinium", "Official Premium",
    "trib The E Street", "V-U2 An Immersive Concert Film", "Ultimate Bar Packages"
]

# --- Helper Function to Fix Event URL ---
def fix_event_url(url):
    if not url:
        return url
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query)
    if "u" in query:
        return query["u"][0]
    return url

# --- FIX #8 : one-liner plus lisible ---
def filter_events_exclude_keywords(events):
    return [
        e for e in events
        if not any(kw.lower() in e.get("name", "").lower() for kw in EXCLUDE_KEYWORDS)
    ]

# --- Fetch tracked artists from DB ---
def get_tracked_artists():
    """Retourne la liste des artistes à suivre depuis la table artist."""
    conn = pymysql.connect(**MYSQL_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT name FROM artist")
            return [r['name'] for r in cur.fetchall()]
    finally:
        conn.close()

# --- Ticketmaster API Functions ---
def get_events_for_artist(api_key, artist_name, country_code=None):
    base_url = "https://app.ticketmaster.com/discovery/v2/events.json"
    params = {
        "apikey": api_key,
        "keyword": artist_name,
        "size": 50
    }
    if country_code:
        params["countryCode"] = country_code
        if country_code == "FR":
            params["locale"] = "fr-FR"
    response = requests.get(base_url, params=params)
    time.sleep(0.3)  # Respect API rate limits
    if response.status_code == 200:
        data = response.json()
        if "_embedded" in data and "events" in data["_embedded"]:
            return data["_embedded"]["events"]
    else:
        # FIX #7 : log des erreurs API (rate limit, clé invalide, etc.)
        print(f"⚠️ API error {response.status_code} for '{artist_name}' / {country_code}")
    return []

def filter_events_by_exact_artist(events, artist_name):
    filtered = []
    for event in events:
        attractions = event.get('_embedded', {}).get('attractions', [])
        for attraction in attractions:
            if attraction.get('name', '').strip().lower() == artist_name.strip().lower():
                filtered.append(event)
                break
    return filtered

def filter_events_exclude_resale(events):
    """Exclut tous les events resale/AXS (ceux dont l'ID commence par 'z7r')."""
    return [
        e for e in events
        if not e.get("id", "").lower().startswith("z7r")
    ]

# --- Discord Webhook ---
def send_discord_webhook(artist, event_name, venue, city, country, event_date, event_url, artist_image=None):
    """
    Envoie la notification de nouvel événement sur les 2 webhooks Discord.
    """
    fixed = fix_event_url(event_url)
    embed = {
        "title": f"New event: {event_name}",
        "description": (
            f"**Artist:** {artist}\n"
            f"**Location:** {venue}, {city}, {country}\n"
            f"**Date:** {event_date}\n"
            f"[Event Link]({fixed})"
        )
    }
    if artist_image:
        embed["thumbnail"] = {"url": artist_image}

    payload = {"username": "Event Bot", "embeds": [embed]}
    headers = {"Content-Type": "application/json"}

    for hook_url in [DISCORD_WEBHOOK_URL, DISCORD_WEBHOOK_URL_2]:
        if not hook_url:
            continue  # On saute si l'URL n'est pas configurée
        try:
            resp = requests.post(hook_url, json=payload, headers=headers, timeout=5)
            if resp.status_code in (200, 204):
                print(f"✅ Notification envoyée sur {hook_url} pour '{event_name}'")
            else:
                print(f"⚠️ Échec sur {hook_url} ({resp.status_code}): {resp.text}")
        except Exception as e:
            print(f"❌ Erreur lors de l'envoi sur {hook_url}: {e}")

# --- Database Functions ---
def update_dw(cursor, artist_name, event, suppress_webhook=False):
    event_ticketmaster_id = event.get('id')
    event_name = event.get('name') or "Unnamed event"
    dates_json = event.get('dates')
    event_date = None
    if dates_json and dates_json.get('start'):
        event_date = dates_json['start'].get('localDate')
    venue_name = None
    city = None
    country = None
    # FIX #2 : suppression de la double assignation event_url
    event_url = event.get('url')
    if '_embedded' in event and 'venues' in event['_embedded'] and event['_embedded']['venues']:
        venue = event['_embedded']['venues'][0]
        venue_name = venue.get('name')
        city = venue.get('city', {}).get('name')
        country = venue.get('country', {}).get('name')
    price_ranges = event.get("priceRanges")
    min_price, max_price, currency = None, None, None
    if price_ranges and isinstance(price_ranges, list) and len(price_ranges) > 0:
        pr = price_ranges[0]
        min_price = pr.get("min")
        max_price = pr.get("max")
        currency = pr.get("currency")
    sql_check = """SELECT COUNT(*) as cnt FROM dw_event 
                   WHERE artist_name = %s AND ticketmaster_event_id = %s AND event_date = %s"""
    cursor.execute(sql_check, (artist_name, event_ticketmaster_id, event_date))
    cnt = cursor.fetchone()['cnt']
    if cnt == 0:
        sql_insert = """INSERT INTO dw_event 
                        (artist_name, ticketmaster_event_id, event_name, event_date, venue_name, city, country, min_price, max_price, currency, event_url)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"""
        cursor.execute(sql_insert, (artist_name, event_ticketmaster_id, event_name, event_date,
                                    venue_name, city, country, min_price, max_price, currency,
                                    fix_event_url(event_url)))
        print(f"Inserted new DW event: '{event_name}' for {artist_name} on {event_date}")
        if not suppress_webhook and SEND_WEBHOOK == 1:
            cursor.execute("SELECT images FROM artist WHERE name = %s", (artist_name,))
            row = cursor.fetchone()
            artist_image = None
            if row and row['images']:
                try:
                    images = json.loads(row['images'])
                    if images and isinstance(images, list):
                        artist_image = images[0].get('url', None)
                except Exception as e:
                    print("Error loading artist image:", e)
            send_discord_webhook(artist_name, event_name, venue_name, city, country,
                                 event_date, event_url, artist_image)

def store_in_ods(cursor, artist_name, event):
    event_ticketmaster_id = event.get('id')
    event_name = event.get('name') or "Unnamed event"
    dates_json = event.get('dates')
    event_date = None
    if dates_json and dates_json.get('start'):
        event_date = dates_json['start'].get('localDate')
    venue_name = None
    city = None
    country = None
    if '_embedded' in event and 'venues' in event['_embedded'] and event['_embedded']['venues']:
        venue = event['_embedded']['venues'][0]
        venue_name = venue.get('name')
        city = venue.get('city', {}).get('name')
        country = venue.get('country', {}).get('name')
    raw_data = json.dumps(event)
    sql = """INSERT INTO ods_event 
             (artist_name, ticketmaster_event_id, event_name, event_date, venue_name, city, country, raw_data)
             VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"""
    cursor.execute(sql, (artist_name, event_ticketmaster_id, event_name, event_date,
                         venue_name, city, country, raw_data))
    print(f"Inserted event into ODS: '{event_name}' for {artist_name}")

def store_artist_and_events(artist_name, events, suppress_webhook=False):
    connection = pymysql.connect(**MYSQL_CONFIG)
    try:
        with connection.cursor() as cursor:
            artist_info = {}
            if events:
                first_event = events[0]
                if ('_embedded' in first_event and 'attractions' in first_event['_embedded'] and
                        first_event['_embedded']['attractions']):
                    attraction = first_event['_embedded']['attractions'][0]
                    artist_info = {
                        'ticketmaster_id': attraction.get('id'),
                        'name': attraction.get('name'),
                        'type': attraction.get('type'),
                        'locale': attraction.get('locale'),
                        'url': attraction.get('url'),
                        'images': json.dumps(attraction.get('images')) if attraction.get('images') else None,
                        'external_links': json.dumps(attraction.get('externalLinks')) if attraction.get('externalLinks') else None,
                        'classifications': json.dumps(attraction.get('classifications')) if attraction.get('classifications') else None,
                        'info': attraction.get('info'),
                        'please_note': attraction.get('pleaseNote')
                    }
            if not artist_info.get('name'):
                artist_info['name'] = artist_name

            cursor.execute("SELECT IdArtist FROM artist WHERE name = %s", (artist_name,))
            artist_row = cursor.fetchone()
            if artist_row:
                IdArtist = artist_row['IdArtist']
            else:
                sql = """INSERT INTO artist 
                         (ticketmaster_id, name, type, locale, url, images, external_links, classifications, info, please_note)
                         VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"""
                cursor.execute(sql, (
                    artist_info.get('ticketmaster_id'),
                    artist_info.get('name'),
                    artist_info.get('type'),
                    artist_info.get('locale'),
                    artist_info.get('url'),
                    artist_info.get('images'),
                    artist_info.get('external_links'),
                    artist_info.get('classifications'),
                    artist_info.get('info'),
                    artist_info.get('please_note')
                ))
                connection.commit()
                IdArtist = cursor.lastrowid

            for event in events:
                if '_embedded' not in event or 'venues' not in event['_embedded'] or not event['_embedded']['venues']:
                    continue
                event_ticketmaster_id = event.get('id')
                event_name = event.get('name') or "Unnamed event"
                event_type = event.get('type')
                event_locale = event.get('locale')
                event_url = event.get('url')
                dates_json = event.get('dates')
                dates = json.dumps(dates_json) if dates_json else None
                event_date = None
                if dates_json and dates_json.get('start'):
                    event_date = dates_json['start'].get('localDate')
                status = None
                if dates_json and dates_json.get('status'):
                    status = dates_json['status'].get('code')
                event_images = json.dumps(event.get('images')) if event.get('images') else None
                price_ranges = json.dumps(event.get('priceRanges')) if event.get('priceRanges') else None
                presale = None
                if event.get("sales") and event["sales"].get("presales"):
                    presale = json.dumps(event["sales"]["presales"])
                seatmap = json.dumps(event.get('seatmap')) if event.get('seatmap') else None
                classifications = json.dumps(event.get('classifications')) if event.get('classifications') else None
                info = event.get('info')
                please_note = event.get('pleaseNote')
                venue = event['_embedded']['venues'][0]
                venue_name = venue.get('name')
                city = venue.get('city', {}).get('name')
                country = venue.get('country', {}).get('name')

                cursor.execute("SELECT COUNT(*) as cnt FROM event WHERE ticketmaster_event_id = %s",
                               (event_ticketmaster_id,))
                cnt = cursor.fetchone()['cnt']
                if cnt == 0:
                    sql = """INSERT INTO event 
                             (ticketmaster_event_id, name, searched_artist, event_type, locale, url,
                              event_date, venue_name, city, country, dates, status, images,
                              price_ranges, presale, seatmap, classifications, info, please_note)
                             VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"""
                    cursor.execute(sql, (
                        event_ticketmaster_id, event_name, artist_name, event_type,
                        event_locale, event_url, event_date, venue_name, city, country,
                        dates, status, event_images, price_ranges, presale, seatmap,
                        classifications, info, please_note
                    ))
                    print(f"Inserted new main event: '{event_name}' for {artist_name} on {event_date}")
            connection.commit()

            for event in events:
                store_in_ods(cursor, artist_name, event)
                update_dw(cursor, artist_name, event, suppress_webhook)
            connection.commit()

    except Exception as e:
        # FIX #4 : rollback en cas d'erreur pour éviter les commits partiels
        connection.rollback()
        print(f"❌ Error while storing data for '{artist_name}': {e}")
    finally:
        connection.close()

# --- Command Functions ---
def cmd_launch_search(suppress_webhook_flag=False):
    """Vide ods_event, récupère dynamiquement les artistes, lance la recherche et stocke."""
    conn = pymysql.connect(**MYSQL_CONFIG)
    try:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE ods_event;")
            conn.commit()
            print("✅ Truncated ods_event")
    finally:
        conn.close()

    artists = get_tracked_artists()
    for artist in artists:
        all_events = []
        for country in COUNTRY_CODES:
            evs = get_events_for_artist(API_KEY, artist, country_code=country)
            all_events.extend(evs)
        ev1 = filter_events_by_exact_artist(all_events, artist)
        ev2 = filter_events_exclude_keywords(ev1)
        ev3 = filter_events_exclude_resale(ev2)
        store_artist_and_events(artist, ev3, suppress_webhook_flag)
        print(f"Finished {artist}: {len(ev3)} events collected.")
    return "Search completed."

def cmd_add_artist(artist_name: str):
    conn = pymysql.connect(**MYSQL_CONFIG)
    try:
        with conn.cursor() as cursor:
            cursor.execute("INSERT IGNORE INTO artist (name) VALUES (%s)", (artist_name,))
            conn.commit()
            print(f"Artist '{artist_name}' added to database.")
    finally:
        conn.close()
    return f"Artist '{artist_name}' added."

def cmd_remove_artist(artist_name: str):
    conn = pymysql.connect(**MYSQL_CONFIG)
    try:
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM artist WHERE name = %s", (artist_name,))
            conn.commit()
            print(f"Artist '{artist_name}' removed from database.")
    finally:
        conn.close()
    return f"Artist '{artist_name}' removed."

def cmd_remove_events(artist_name):
    connection = pymysql.connect(**MYSQL_CONFIG)
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM dw_event WHERE artist_name = %s", (artist_name,))
        connection.commit()
    connection.close()
    print(f"Events for {artist_name} removed from DW.")
    return f"Events for artist {artist_name} removed from DW."

def cmd_list_events_return(artist_name):
    connection = pymysql.connect(**MYSQL_CONFIG)
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM dw_event WHERE LOWER(artist_name) = LOWER(%s)", (artist_name,))
        events = cursor.fetchall()
    connection.close()
    return events

def cmd_list_artists():
    connection = pymysql.connect(**MYSQL_CONFIG)
    with connection.cursor() as cursor:
        cursor.execute("SELECT name FROM artist ORDER BY name ASC")
        results = cursor.fetchall()
    connection.close()
    if not results:
        return "No artists found."
    return [row['name'] for row in results]

def cmd_show_seatmap(artist_name, event_date):
    connection = pymysql.connect(**MYSQL_CONFIG)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT seatmap, name as event_name FROM event WHERE LOWER(searched_artist)=LOWER(%s) AND event_date=%s LIMIT 1",
            (artist_name, event_date)
        )
        result = cursor.fetchone()
    connection.close()
    if result:
        seatmap_json = result.get("seatmap")
        if seatmap_json:
            try:
                seatmap = json.loads(seatmap_json)
                seatmap_url = seatmap.get("staticUrl")
                if seatmap_url:
                    return seatmap_url
                return f"No seatmap URL found for event '{result['event_name']}'."
            except Exception as e:
                return f"Error parsing seatmap: {e}"
        return "No seatmap data available for this event."
    return "No event found for this artist on that date."

def cmd_launch_search_for_artist(artist: str, suppress_webhook_flag: bool = False) -> str:
    # FIX #3 : on ne tronque plus ods_event globalement ici —
    # on insère juste pour cet artiste sans écraser les données des autres
    all_events = []
    for country in COUNTRY_CODES:
        all_events += get_events_for_artist(API_KEY, artist, country_code=country)
    ev1 = filter_events_by_exact_artist(all_events, artist)
    ev2 = filter_events_exclude_keywords(ev1)
    ev3 = filter_events_exclude_resale(ev2)
    store_artist_and_events(artist, ev3, suppress_webhook_flag)
    return f"Finished {artist}: {len(ev3)} events collected."

# --- Bot setup ---
@tasks.loop(time=[dtime(8, 0, 0), dtime(14, 0, 0)])
async def scheduled_search():
    # FIX #1 : get_running_loop() à la place de get_event_loop() (déprécié Python 3.10+)
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, cmd_launch_search, False)
    print("Scheduled search completed.")

class MyBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        await self.tree.sync()
        scheduled_search.start()

bot = MyBot()

@bot.tree.command(name="search", description="Launch event search")
@app_commands.describe(webhook_flag="1 to send webhooks, 0 to suppress")
async def slash_search(interaction: discord.Interaction, webhook_flag: str = "1"):
    await interaction.response.send_message("Launching event search…", ephemeral=True)
    suppress = (webhook_flag == "0")
    # FIX #1 : get_running_loop()
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, cmd_launch_search, suppress)
    await interaction.followup.send(result)

@bot.tree.command(name="add_artist", description="Add an artist to track")
@app_commands.describe(artist_name="Name of the artist to add")
async def slash_add_artist(interaction: discord.Interaction, artist_name: str):
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, cmd_add_artist, artist_name)
    await interaction.response.send_message(result)

@bot.tree.command(name="remove_artist", description="Stop tracking an artist")
@app_commands.describe(artist_name="Name of the artist to remove")
async def slash_remove_artist(interaction: discord.Interaction, artist_name: str):
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, cmd_remove_artist, artist_name)
    await interaction.response.send_message(result)

@bot.tree.command(name="remove_events", description="Remove all DW events for an artist")
@app_commands.describe(artist_name="Artist whose DW events to clear")
async def slash_remove_events(interaction: discord.Interaction, artist_name: str):
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, cmd_remove_events, artist_name)
    await interaction.response.send_message(result)

@bot.tree.command(name="list_events", description="List DW events for an artist")
@app_commands.describe(artist_name="Artist whose events to list")
async def slash_list_events(interaction: discord.Interaction, artist_name: str):
    await interaction.response.defer()
    loop = asyncio.get_running_loop()
    events = await loop.run_in_executor(None, cmd_list_events_return, artist_name)
    if not events:
        return await interaction.followup.send(f"No events found for {artist_name}.")
    per_page = 10
    for i in range(0, len(events), per_page):
        chunk = events[i:i+per_page]
        title = f"Events for {artist_name}"
        if i > 0:
            title += f" (page {i//per_page+1})"
        embed = discord.Embed(title=title, color=0x00FF00)
        # FIX #9 : protection contre la limite Discord (25 champs max par embed)
        for ev in chunk[:25]:
            name = ev['event_name'] or "Unnamed"
            v = ev['venue_name'] or "Unknown"
            cty = ev['city'] or ""
            cn = ev['country'] or ""
            dt = ev['event_date'] or ""
            mn = ev.get('min_price') or 'N/A'
            mx = ev.get('max_price') or 'N/A'
            cur = ev.get('currency') or ''
            url = ev.get('event_url') or 'N/A'
            field_value = f"📍 {v}, {cty}, {cn}\n📅 {dt}\n💰 {mn}–{mx} {cur}\n🔗 [Link]({url})"
            # Tronquer si la valeur dépasse 1024 caractères (limite Discord par champ)
            if len(field_value) > 1024:
                field_value = field_value[:1021] + "..."
            embed.add_field(name=name[:256], value=field_value, inline=False)
        await interaction.followup.send(embed=embed)

@bot.tree.command(name="list_artists", description="Show all tracked artists")
async def slash_list_artists(interaction: discord.Interaction):
    loop = asyncio.get_running_loop()
    artists = await loop.run_in_executor(None, cmd_list_artists)
    if isinstance(artists, str):
        await interaction.response.send_message(artists)
    else:
        embed = discord.Embed(
            title="Tracked Artists",
            description="\n".join(artists),
            color=0x00FF00
        )
        await interaction.response.send_message(embed=embed)

@bot.tree.command(name="map", description="Get seating map for an event")
@app_commands.describe(args='Use: "Artist Name" YYYY-MM-DD')
async def slash_map(interaction: discord.Interaction, args: str):
    try:
        parts = shlex.split(args)
    except ValueError:
        return await interaction.response.send_message(
            "❌ Syntax error. Use: `\"Artist Name\" YYYY-MM-DD`", ephemeral=True
        )
    if len(parts) != 2:
        return await interaction.response.send_message(
            "❌ Usage: `\"Artist Name\" YYYY-MM-DD`", ephemeral=True
        )
    artist_name, event_date = parts
    await interaction.response.defer()
    loop = asyncio.get_running_loop()
    seatmap_url = await loop.run_in_executor(None, cmd_show_seatmap, artist_name, event_date)
    if seatmap_url.startswith("http"):
        embed = discord.Embed(
            title=f"Seatmap for {artist_name} on {event_date}",
            description=f"[View Seatmap]({seatmap_url})",
            color=0x00FF00
        )
        await interaction.followup.send(embed=embed)
    else:
        await interaction.followup.send(seatmap_url)

@bot.tree.command(name="search_artist", description="Launch event search for a single artist")
@app_commands.describe(artist_name="Exact name of the artist to search", webhook_flag="1 to send webhooks, 0 to suppress")
async def slash_search_artist(interaction: discord.Interaction, artist_name: str, webhook_flag: str = "1"):
    await interaction.response.defer(thinking=True)
    suppress = (webhook_flag == "0")
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, cmd_launch_search_for_artist, artist_name, suppress)
    await interaction.followup.send(result)

bot.run(DISCORD_BOT_TOKEN)