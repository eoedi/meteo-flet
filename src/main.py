"""Application météo Edmon, interface robuste pour Flet 0.28.3."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime

import flet as ft
import services

BLUE = "#1769AA"
BLUE_DARK = "#0A3D69"
ORANGE = "#F28C28"
INK = "#183044"
MUTED = "#6B8090"
PALE = "#F3F7FA"
WHITE = "#FFFFFF"


def safe_update(control):
    """Update only controls already mounted; Flet asserts for detached controls."""
    if control is None:
        return
    try:
        control.update()
    except AssertionError:
        # Startup callbacks and asynchronous UI work can race with mounting.
        # The next page/layout update will render the latest control state.
        return


def main(page: ft.Page):
    page.title = "Météo — Edmon"
    page.theme = ft.Theme(color_scheme_seed=ft.Colors.BLUE)
    page.theme_mode = ft.ThemeMode.LIGHT
    page.bgcolor = PALE
    page.padding = 0

    def storage_get(key, default=None):
        try:
            return page.client_storage.get(key) if page.client_storage.contains_key(key) else default
        except Exception:
            return default

    def storage_set(key, value):
        try:
            page.client_storage.set(key, value)
        except Exception:
            pass

    page.theme_mode = ft.ThemeMode.DARK if storage_get("meteo_theme") == "dark" else ft.ThemeMode.LIGHT
    favorites = storage_get("meteo_favorites", [])
    if isinstance(favorites, str):
        try:
            favorites = json.loads(favorites)
        except (TypeError, ValueError):
            favorites = []
    if not isinstance(favorites, list):
        favorites = []

    state = {"city": None, "data": None, "search_id": 0}

    def label(value, size=14, color=INK, weight=None):
        return ft.Text(str(value), size=size, color=color, weight=weight)

    def section_title(title, icon=None):
        items = [label(title.upper(), 11, MUTED, ft.FontWeight.BOLD)]
        if icon:
            items.append(ft.Icon(icon, color=BLUE, size=18))
        return ft.Row(items, alignment=ft.MainAxisAlignment.SPACE_BETWEEN)

    def card(content, padding=16, bgcolor=WHITE):
        return ft.Container(content=content, padding=padding, bgcolor=bgcolor,
                            border_radius=20)

    def show_message(message):
        error_text.value = message
        error_card.visible = bool(message)
        safe_update(page)

    def city_title(city):
        return ", ".join(filter(None, [city.get("name"), city.get("admin1"), city.get("country")]))

    def format_num(value, suffix=""):
        try:
            return f"{round(float(value))}{suffix}"
        except (TypeError, ValueError):
            return "—"

    def refresh_favorites():
        favorite_row.controls.clear()
        for city in favorites:
            name = city.get("name", "Ville")
            favorite_row.controls.append(ft.Container(
                content=ft.Row([ft.Icon(ft.Icons.STAR, size=14, color=ORANGE), label(name, 12)], spacing=5),
                padding=ft.padding.symmetric(horizontal=11, vertical=7),
                bgcolor="#EAF3FA", border_radius=18,
                on_click=lambda e, selected=city: load_city(selected),
                ink=True, tooltip=f"Afficher {name}"))
        favorite_section.visible = bool(favorite_row.controls)
        safe_update(favorite_row)
        safe_update(favorite_section)

    def toggle_favorite(_=None):
        city = state["city"]
        if not city:
            return
        existing = next((item for item in favorites if item.get("id") == city.get("id")), None)
        if existing:
            favorites.remove(existing)
        else:
            favorites.insert(0, city)
            del favorites[12:]
        storage_set("meteo_favorites", json.dumps(favorites, ensure_ascii=False))
        refresh_favorites()
        update_favorite_button()

    def update_favorite_button():
        city = state["city"]
        is_favorite = bool(city and any(item.get("id") == city.get("id") for item in favorites))
        favorite_button.icon = ft.Icons.STAR if is_favorite else ft.Icons.STAR_BORDER
        favorite_button.tooltip = "Retirer des favoris" if is_favorite else "Ajouter aux favoris"

    def draw_weather(data):
        current = data.get("current", {})
        weather_name, emoji = services.condition(current.get("weather_code"))
        weather_icon.value = emoji
        temp_label.value = format_num(current.get("temperature_2m"), "°")
        condition_label.value = weather_name
        feels_value.value = format_num(current.get("apparent_temperature"), "°")
        humidity_value.value = format_num(current.get("relative_humidity_2m"), "%")
        wind_value.value = format_num(current.get("wind_speed_10m"), " km/h")
        render_alerts(data)
        render_hourly(data)
        render_daily(data)
        update_favorite_button()

    def render_alerts(data):
        alerts_row.controls.clear()
        for message in services.alerts(data):
            alerts_row.controls.append(ft.Container(
                content=label(message, 13, "#743B09", ft.FontWeight.W_600),
                padding=ft.padding.symmetric(horizontal=14, vertical=11),
                bgcolor="#FFF0DC", border=ft.border.all(1, "#FFD09A"), border_radius=14))
        alerts_section.visible = bool(alerts_row.controls)
        safe_update(alerts_section)

    def render_hourly(data):
        hourly = services.next_24h(data)
        times = hourly.get("time", [])[:24]
        temperatures = hourly.get("temperature_2m", [])[:24]
        codes = hourly.get("weather_code", [])[:24]
        day_flags = hourly.get("is_day", [])[:24]
        hourly_row.controls.clear()
        for index, stamp in enumerate(times):
            try:
                time_text = datetime.fromisoformat(stamp).strftime("%H:%M")
            except (TypeError, ValueError):
                time_text = "—"
            temp = temperatures[index] if index < len(temperatures) else None
            weather_code = codes[index] if index < len(codes) else None
            _, weather_emoji = services.condition(weather_code)
            if index < len(day_flags) and not day_flags[index] and weather_code in (0, 1):
                weather_emoji = "🌙"
            hourly_row.controls.append(ft.Container(
                content=ft.Column([label(time_text, 11, MUTED),
                                   label(weather_emoji, 19),
                                   label(format_num(temp, "°"), 13, INK, ft.FontWeight.BOLD)],
                                  horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=6),
                width=67, padding=ft.padding.symmetric(vertical=10, horizontal=5),
                bgcolor="#F5F9FC", border_radius=14))
        if not hourly_row.controls:
            hourly_row.controls.append(label("Prévisions horaires indisponibles.", 13, MUTED))
        safe_update(hourly_row)

    def render_daily(data):
        daily = data.get("daily", {})
        dates = daily.get("time", [])[:7]
        highs = daily.get("temperature_2m_max", [])
        lows = daily.get("temperature_2m_min", [])
        codes = daily.get("weather_code", [])
        daily_column.controls.clear()
        for index, stamp in enumerate(dates):
            try:
                date = datetime.fromisoformat(stamp)
                day_name = "Aujourd’hui" if index == 0 else date.strftime("%a").capitalize()
                day_date = date.strftime("%d/%m")
            except (TypeError, ValueError):
                day_name, day_date = "Jour", ""
            description, emoji = services.condition(codes[index] if index < len(codes) else None)
            high = highs[index] if index < len(highs) else None
            low = lows[index] if index < len(lows) else None
            daily_column.controls.append(ft.Container(
                content=ft.Row([
                    ft.Column([label(day_name, 13, INK, ft.FontWeight.W_600), label(day_date, 11, MUTED)], spacing=2, width=82),
                    label(emoji, 22),
                    ft.Container(content=label(description, 12, MUTED), expand=True),
                    label(format_num(high, "°"), 14, INK, ft.FontWeight.BOLD),
                    label(format_num(low, "°"), 13, MUTED),
                ], spacing=9, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.padding.symmetric(horizontal=9, vertical=8), border_radius=12,
                bgcolor="#F5F9FC", expand=True))
        if not daily_column.controls:
            daily_column.controls.append(label("Prévisions quotidiennes indisponibles.", 13, MUTED))
        safe_update(daily_column)

    def finish_load(city, data=None, error=None):
        if state["city"] != city:
            return
        progress.visible = False
        if error or not data:
            error_card.visible = True
            error_text.value = f"Impossible de charger la météo : {error or 'aucune donnée reçue'}"
            status_text.value = "La météo n’a pas pu être mise à jour."
        else:
            state["data"] = data
            city_label.value = city_title(city)
            meta_label.value = "Prévisions locales · Open-Meteo"
            draw_weather(data)
            error_card.visible = False
            status_text.value = "Données fournies par Open-Meteo · mise à jour en direct"
        safe_update(page)

    def load_city(city):
        if not city or city.get("latitude") is None or city.get("longitude") is None:
            show_message("Cette ville ne contient pas de coordonnées utilisables.")
            return
        state["city"], state["data"] = city, None
        storage_set("meteo_last_city", json.dumps(city, ensure_ascii=False))
        city_label.value = city_title(city)
        meta_label.value = "Chargement des conditions locales…"
        temp_label.value = "—°"
        condition_label.value = "Mise à jour des prévisions"
        weather_icon.value = "🌤️"
        status_text.value = "Connexion à Open-Meteo…"
        progress.visible = True
        error_card.visible = False
        update_favorite_button()
        safe_update(page)

        def worker():
            try:
                data = services.get_forecast(city["latitude"], city["longitude"])
                page.run_thread(lambda: finish_load(city, data=data))
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                page.run_thread(lambda: finish_load(city, error=message))
        threading.Thread(target=worker, daemon=True).start()

    def choose_city(city):
        state["search_id"] += 1
        search_field.value = city.get("name", "")
        suggestions.controls.clear()
        suggestions_box.visible = False
        safe_update(suggestions)
        safe_update(suggestions_box)
        load_city(city)

    def display_suggestions(results, token):
        if token != state["search_id"]:
            return
        suggestions.controls.clear()
        for city in results:
            subtitle = " · ".join(filter(None, [city.get("admin1"), city.get("country")]))
            suggestions.controls.append(ft.ListTile(
                leading=ft.Icon(ft.Icons.LOCATION_CITY, color=BLUE),
                title=label(city.get("name", "Ville"), 14, INK, ft.FontWeight.W_600),
                subtitle=label(subtitle, 12, MUTED) if subtitle else None,
                on_click=lambda e, selected=city: choose_city(selected)))
        suggestions_box.visible = bool(results)
        safe_update(suggestions)
        safe_update(suggestions_box)

    def search_change(event):
        query = (event.control.value or "").strip()
        state["search_id"] += 1
        token = state["search_id"]
        suggestions.controls.clear()
        suggestions_box.visible = False
        safe_update(suggestions)
        safe_update(suggestions_box)
        if len(query) < 2:
            return
        def worker():
            time.sleep(0.35)
            if token != state["search_id"]:
                return
            try:
                results = services.search_cities(query, limit=6)
            except Exception:
                results = []
            page.run_thread(lambda: display_suggestions(results, token))
        threading.Thread(target=worker, daemon=True).start()

    def submit_search(_=None):
        query = (search_field.value or "").strip()
        if len(query) < 2:
            return
        state["search_id"] += 1
        token = state["search_id"]
        status_text.value = "Recherche de la ville…"
        safe_update(page)
        def worker():
            try:
                results = services.search_cities(query, limit=6)
            except Exception as exc:
                message = f"Erreur de recherche : {type(exc).__name__}: {exc}"
                page.run_thread(lambda: show_message(message))
                return
            def finish_search():
                if token != state["search_id"]:
                    return
                if results:
                    choose_city(results[0])
                else:
                    show_message(f"Aucune ville trouvée pour « {query} ». Vérifiez l’orthographe.")
                    status_text.value = "Essayez un autre nom de ville."
                    safe_update(page)
            page.run_thread(finish_search)
        threading.Thread(target=worker, daemon=True).start()

    def locate_done(result=None, error=None):
        if error:
            progress.visible = False
            show_message(f"Localisation indisponible : {error}")
            return
        if not result or not result.get("success"):
            progress.visible = False
            show_message("Localisation par adresse IP indisponible. Recherchez une ville.")
            return
        city = {"name": result.get("city") or "Ma position", "admin1": result.get("region"),
                "country": result.get("country"), "country_code": result.get("country_code"),
                "latitude": result.get("latitude"), "longitude": result.get("longitude"),
                "id": f"ip-{result.get('latitude')}-{result.get('longitude')}"}
        load_city(city)

    def locate_click(_=None):
        progress.visible = True
        status_text.value = "Localisation estimée par adresse IP…"
        error_card.visible = False
        safe_update(page)
        def worker():
            try:
                result = services.locate()
                page.run_thread(lambda: locate_done(result=result))
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                page.run_thread(lambda: locate_done(error=message))
        threading.Thread(target=worker, daemon=True).start()

    def toggle_theme(_=None):
        page.theme_mode = ft.ThemeMode.DARK if page.theme_mode != ft.ThemeMode.DARK else ft.ThemeMode.LIGHT
        page.bgcolor = "#101A23" if page.theme_mode == ft.ThemeMode.DARK else PALE
        theme_button.icon = ft.Icons.LIGHT_MODE if page.theme_mode == ft.ThemeMode.DARK else ft.Icons.DARK_MODE
        storage_set("meteo_theme", "dark" if page.theme_mode == ft.ThemeMode.DARK else "light")
        safe_update(page)

    search_field = ft.TextField(hint_text="Rechercher une ville…", prefix_icon=ft.Icons.SEARCH,
        border=ft.InputBorder.OUTLINE, border_radius=14, text_size=14,
        content_padding=ft.padding.symmetric(horizontal=13, vertical=12),
        on_change=search_change, on_submit=submit_search, expand=True, autofocus=False)
    search_button = ft.IconButton(icon=ft.Icons.SEARCH, icon_color=WHITE,
        bgcolor=BLUE, tooltip="Rechercher", on_click=submit_search)
    theme_button = ft.IconButton(icon=ft.Icons.DARK_MODE, icon_color=BLUE,
        tooltip="Changer de thème", on_click=toggle_theme)
    if page.theme_mode == ft.ThemeMode.DARK:
        theme_button.icon = ft.Icons.LIGHT_MODE
    favorite_button = ft.IconButton(icon=ft.Icons.STAR_BORDER, icon_color=WHITE,
        icon_size=25, tooltip="Ajouter aux favoris", on_click=toggle_favorite)

    city_label = ft.Text("Votre météo", size=22, color=WHITE, weight=ft.FontWeight.BOLD,
        max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, expand=True)
    meta_label = ft.Text("Prévisions météo locales", size=13, color="#DCEBFA")
    temp_label = ft.Text("—°", size=62, color=WHITE, weight=ft.FontWeight.W_600)
    condition_label = ft.Text("Choisissez une ville pour commencer", size=14, color="#EAF4FD")
    weather_icon = ft.Text("🌤️", size=53)
    feels_value = label("—", 21, INK, ft.FontWeight.BOLD)
    humidity_value = label("—", 21, INK, ft.FontWeight.BOLD)
    wind_value = label("—", 21, INK, ft.FontWeight.BOLD)
    progress = ft.ProgressRing(width=18, height=18, stroke_width=2, visible=True)
    status_text = label("Chargement de la météo…", 12, MUTED)
    error_text = label("", 13, "#8A2D20")
    error_card = ft.Container(content=error_text, padding=12, bgcolor="#FFF0ED",
        border=ft.border.all(1, "#F2B8AE"), border_radius=14, visible=False)

    suggestions = ft.Column(spacing=0, tight=True)
    suggestions_box = ft.Container(content=suggestions, bgcolor=WHITE,
        border=ft.border.all(1, "#E5EDF2"), border_radius=14, visible=False)
    favorite_row = ft.Row(wrap=True, spacing=8, run_spacing=7)
    favorite_section = ft.Column([section_title("Vos villes"), favorite_row], spacing=8, visible=False)
    alerts_row = ft.Column(spacing=8)
    alerts_section = ft.Column([alerts_row], spacing=0, visible=False)
    hourly_row = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=8, vertical_alignment=ft.CrossAxisAlignment.START)
    daily_column = ft.Column(spacing=6)

    header = ft.Row([
        ft.Row([ft.Container(content=ft.Icon(ft.Icons.WB_CLOUDY, color=WHITE, size=22),
                             bgcolor=ORANGE, padding=9, border_radius=12),
                ft.Column([label("MÉTÉO", 17, INK, ft.FontWeight.BOLD),
                           label("VOTRE TEMPS, EN CLAIR", 9, MUTED, ft.FontWeight.BOLD)], spacing=0)], spacing=10),
        theme_button], alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER)

    current_card = ft.Container(content=ft.Column([
        ft.Row([ft.Column([city_label, meta_label], spacing=4, expand=True), favorite_button],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
               vertical_alignment=ft.CrossAxisAlignment.START),
        ft.Row([ft.Column([temp_label, condition_label], spacing=0, expand=True), weather_icon],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
               vertical_alignment=ft.CrossAxisAlignment.CENTER),
    ], spacing=8), padding=20, border_radius=22,
        gradient=ft.LinearGradient(begin=ft.Alignment(-1, -1), end=ft.Alignment(1, 1),
                                   colors=["#2787D8", BLUE_DARK]))

    def metric(icon, title, value_control):
        return ft.Container(content=ft.Row([
            ft.Icon(icon, size=18, color=ORANGE),
            ft.Column([label(title.upper(), 9, MUTED, ft.FontWeight.BOLD), value_control], spacing=3)
        ], spacing=9), bgcolor=WHITE, padding=12, border_radius=15,
            border=ft.border.all(1, "#E8EEF3"), expand=True)

    details = ft.ResponsiveRow([
        metric(ft.Icons.THERMOSTAT, "Ressenti", feels_value),
        metric(ft.Icons.WATER_DROP, "Humidité", humidity_value),
        metric(ft.Icons.AIR, "Vent", wind_value),
    ], columns=12, spacing=8, run_spacing=8)

    hourly_card = card(ft.Column([section_title("Prochaines 24 heures", ft.Icons.SHOW_CHART), hourly_row], spacing=12))
    daily_card = card(ft.Column([section_title("Prévisions quotidiennes", ft.Icons.CALENDAR_MONTH), daily_column], spacing=12))

    left_column = ft.Column([favorite_section, alerts_section, current_card, details], spacing=13,
                            horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    right_column = ft.Column([hourly_card, daily_card], spacing=13,
                             horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    dashboard = ft.Row([], spacing=18, vertical_alignment=ft.CrossAxisAlignment.START)

    location_button = ft.IconButton(icon=ft.Icons.MY_LOCATION, icon_color=BLUE,
        tooltip="Utiliser ma position approximative", on_click=locate_click)
    search_row = ft.Row([search_field, search_button, location_button], spacing=5, expand=True)

    content_column = ft.Column([
        header,
        search_row,
        suggestions_box,
        dashboard,
        ft.Row([progress, status_text], spacing=9, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        error_card,
        ft.Text("Données météo : Open-Meteo · Localisation approximative par adresse IP",
                size=10, color=MUTED, text_align=ft.TextAlign.CENTER),
    ], spacing=13, tight=False, expand=True,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    content_host = ft.Container(content=content_column, expand=True, alignment=ft.alignment.top_center)
    app_scroll = ft.Column([content_host], expand=True, scroll=ft.ScrollMode.AUTO,
                           horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=0)
    safe_area = ft.SafeArea(content=app_scroll, expand=True)

    def resize_content(event=None):
        # Debounce resize bursts; cached weather is redrawn from memory only.
        width = getattr(page, "width", None)
        try:
            width = float(width or 600)
        except (TypeError, ValueError):
            width = 600
        layout = "narrow" if width < 700 else ("medium" if width < 1100 else "wide")
        if state.get("resize_timer"):
            state["resize_timer"].cancel()

        def apply_layout():
            if state.get("layout") == layout:
                return
            state["layout"] = layout
            pad = 14 if layout == "narrow" else (22 if layout == "medium" else 30)
            content_host.padding = ft.padding.only(left=pad, right=pad,
                top=18 if layout == "narrow" else 24, bottom=26)
            if layout == "wide":
                dashboard.controls = [ft.Container(content=left_column, expand=1),
                                      ft.Container(content=right_column, expand=1)]
            else:
                dashboard.controls = [ft.Container(content=ft.Column(
                    [favorite_section, alerts_section, current_card, details, hourly_card, daily_card],
                    spacing=13, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), expand=True)]
            for item in details.controls:
                item.col = {"xs": 12} if layout == "narrow" else {"xs": 4}
            if state.get("data"):
                draw_weather(state["data"])
            try:
                safe_update(page)
            except Exception:
                pass

        def dispatch_layout():
            try:
                page.run_thread(apply_layout)
            except Exception:
                apply_layout()

        timer = threading.Timer(0.12, dispatch_layout)
        timer.daemon = True
        state["resize_timer"] = timer
        timer.start()

    page.on_resize = resize_content
    page.add(safe_area)
    initial_width = getattr(page, "width", None) or 600
    initial_layout = "narrow" if initial_width < 700 else ("medium" if initial_width < 1100 else "wide")
    state["layout"] = None
    resize_content()
    if state.get("resize_timer"):
        state["resize_timer"].cancel()
    state["layout"] = initial_layout
    pad = 14 if initial_layout == "narrow" else (22 if initial_layout == "medium" else 30)
    content_host.padding = ft.padding.only(left=pad, right=pad,
        top=18 if initial_layout == "narrow" else 24, bottom=26)
    if initial_layout == "wide":
        dashboard.controls = [ft.Container(content=left_column, expand=1),
                              ft.Container(content=right_column, expand=1)]
    else:
        dashboard.controls = [ft.Container(content=ft.Column(
            [favorite_section, alerts_section, current_card, details, hourly_card, daily_card],
            spacing=13, horizontal_alignment=ft.CrossAxisAlignment.STRETCH), expand=True)]
    for item in details.controls:
        item.col = {"xs": 12} if initial_layout == "narrow" else {"xs": 4}
    refresh_favorites()

    last = storage_get("meteo_last_city")
    if isinstance(last, str):
        try:
            last = json.loads(last)
        except (TypeError, ValueError):
            last = None
    if isinstance(last, dict) and last.get("latitude") is not None:
        load_city(last)
    else:
        locate_click()


if __name__ == "__main__":
    ft.app(target=main)
