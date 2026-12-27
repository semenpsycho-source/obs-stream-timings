import obspython as obs
import urllib.request
import threading
import datetime
import os
import re
import glob
import time

hotkey_id = obs.OBS_INVALID_HOTKEY_ID
save_dir = ""
twitch_login = ""
offset_seconds = 30

categories_list = []
current_title = ""
active_txt_path = ""
lock = threading.Lock()


def script_description():
    return "Работает в фоне без окон консоли. Записывает тайминги по клавише, собирает все категории Twitch за стрим через запятую и переименовывает видео + .txt после остановки записи."


def script_properties():
    props = obs.obs_properties_create()
    obs.obs_properties_add_path(props, "save_dir", "Папка для видео и таймингов", obs.OBS_PATH_DIRECTORY, None, None)
    obs.obs_properties_add_text(props, "twitch_login", "Ваш никнейм на Twitch (латиницей)", obs.OBS_TEXT_DEFAULT)
    obs.obs_properties_add_int(props, "offset", "Сдвиг назад (секунд)", 0, 3600, 1)
    return props


def script_defaults(settings):
    obs.obs_data_set_default_string(settings, "save_dir", "")
    obs.obs_data_set_default_int(settings, "offset", 30)


def script_update(settings):
    global save_dir, twitch_login, offset_seconds
    save_dir = obs.obs_data_get_string(settings, "save_dir")
    twitch_login = obs.obs_data_get_string(settings, "twitch_login").strip()
    offset_seconds = obs.obs_data_get_int(settings, "offset")


def sanitize_filename(name):
    if not name:
        return ""
    clean = re.sub(r'[\\/:*?"<>|\r\n]', "", name).strip()
    return clean


def fetch_twitch_worker():
    global current_title
    if not twitch_login:
        return

    base = "https://decapi.me" + "/twitch/"
    headers = {"User-Agent": "Mozilla/5.0"}

    try:
        req_game = urllib.request.Request(base + "game/" + twitch_login, headers=headers)
        with urllib.request.urlopen(req_game, timeout=6) as resp:
            raw_game = resp.read().decode("utf-8", errors="ignore")
            game = sanitize_filename(raw_game)
            if game and "User not found" not in game and "error" not in game.lower():
                with lock:
                    if game not in categories_list:
                        categories_list.append(game)
    except Exception:
        pass

    try:
        req_title = urllib.request.Request(base + "title/" + twitch_login, headers=headers)
        with urllib.request.urlopen(req_title, timeout=6) as resp:
            raw_title = resp.read().decode("utf-8", errors="ignore")
            title = sanitize_filename(raw_title)
            if title and "User not found" not in title and "error" not in title.lower():
                with lock:
                    current_title = title
    except Exception:
        pass


def fetch_twitch_async():
    t = threading.Thread(target=fetch_twitch_worker, daemon=True)
    t.start()


def format_time(ms):
    total_sec = int(ms // 1000) - offset_seconds
    if total_sec < 0:
        total_sec = 0
    hours = total_sec // 3600
    minutes = (total_sec % 3600) // 60
    seconds = total_sec % 60
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def on_hotkey(pressed):
    global active_txt_path
    if not pressed:
        return
    if not save_dir:
        print("[timings.py] Папка для сохранения не задана. Укажите её в настройках скрипта.")
        return

    fetch_twitch_async()

    output = obs.obs_frontend_get_recording_output()
    is_active = obs.obs_output_active(output)

    if not is_active:
        obs.obs_output_release(output)
        output = obs.obs_frontend_get_streaming_output()
        is_active = obs.obs_output_active(output)

    if is_active:
        os.makedirs(save_dir, exist_ok=True)
        if not active_txt_path:
            session_id = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            active_txt_path = os.path.join(save_dir, f"temp_timings_{session_id}.txt")

        frames = obs.obs_output_get_total_frames(output)
        ovi = obs.obs_video_info()
        obs.obs_get_video_info(ovi)
        fps = ovi.fps_num / ovi.fps_den if ovi.fps_den else 60.0
        ms = (frames / fps) * 1000.0

        timestamp = format_time(ms)
        with lock:
            game_label = categories_list[-1] if categories_list else "Stream"

        line = f"{timestamp} [{game_label}]\n"
        with open(active_txt_path, "a", encoding="utf-8") as f:
            f.write(line)
        print(f"[timings.py] Записан тайминг: {line.strip()}")

    obs.obs_output_release(output)


def get_unique_base_path(directory, base_name):
    candidate = os.path.join(directory, base_name)
    if not (os.path.exists(candidate + ".txt") or os.path.exists(candidate + ".mp4") or os.path.exists(candidate + ".mkv")):
        return candidate

    idx = 2
    while True:
        numbered = os.path.join(directory, f"{base_name} ({idx})")
        if not (os.path.exists(numbered + ".txt") or os.path.exists(numbered + ".mp4") or os.path.exists(numbered + ".mkv")):
            return numbered
        idx += 1


def finalize_worker(last_rec_hint):
    # Ждём 2 секунды, пока OBS полностью закроет файл видео после остановки записи
    time.sleep(2.0)
    fetch_twitch_worker()

    global active_txt_path
    with lock:
        cats_str = ", ".join(categories_list) if categories_list else "Stream"
        title_str = current_title

    date_str = datetime.datetime.now().strftime("%Y-%m-%d")
    if title_str:
        final_base_name = f"{cats_str} - {title_str} ({date_str})"
    else:
        final_base_name = f"{cats_str} ({date_str})"

    if len(final_base_name) > 180:
        final_base_name = final_base_name[:180].strip()

    target_base = get_unique_base_path(save_dir, final_base_name)

    # 1. Переименовываем файл таймингов
    if active_txt_path and os.path.exists(active_txt_path):
        os.replace(active_txt_path, target_base + ".txt")
        active_txt_path = ""

    # 2. Находим свежее видео (через подсказку OBS или самый новый файл в папке)
    video_to_rename = ""
    if last_rec_hint and os.path.exists(last_rec_hint):
        video_to_rename = last_rec_hint
    else:
        files = glob.glob(os.path.join(save_dir, "*.mp4")) + glob.glob(os.path.join(save_dir, "*.mkv"))
        if files:
            newest = max(files, key=os.path.getmtime)
            if time.time() - os.path.getmtime(newest) < 30:
                video_to_rename = newest

    if video_to_rename and os.path.exists(video_to_rename):
        ext = os.path.splitext(video_to_rename)[1]
        os.replace(video_to_rename, target_base + ext)
        print(f"[timings.py] Файлы переименованы в: {os.path.basename(target_base)}")

    with lock:
        categories_list.clear()


def on_event(event):
    global active_txt_path, current_title
    if event in (obs.OBS_FRONTEND_EVENT_RECORDING_STARTING, obs.OBS_FRONTEND_EVENT_STREAMING_STARTING):
        with lock:
            categories_list.clear()
            current_title = ""
        active_txt_path = ""
        fetch_twitch_async()
    elif event == obs.OBS_FRONTEND_EVENT_RECORDING_STOPPED:
        last_rec = obs.obs_frontend_get_last_recording() or ""
        t = threading.Thread(target=finalize_worker, args=(last_rec,), daemon=True)
        t.start()


def script_load(settings):
    global hotkey_id
    hotkey_id = obs.obs_hotkey_register_frontend("save_offset_timestamp_py", "Сохранить тайминг", on_hotkey)
    hotkey_save_array = obs.obs_data_get_array(settings, "save_offset_timestamp_py")
    obs.obs_hotkey_load(hotkey_id, hotkey_save_array)
    obs.obs_data_array_release(hotkey_save_array)
    obs.obs_frontend_add_event_callback(on_event)


def script_save(settings):
    hotkey_save_array = obs.obs_hotkey_save(hotkey_id)
    obs.obs_data_set_array(settings, "save_offset_timestamp_py", hotkey_save_array)
    obs.obs_data_array_release(hotkey_save_array)
