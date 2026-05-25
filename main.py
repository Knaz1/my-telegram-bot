import os
import time
import telebot
import re
import requests

print("[ОК] Скрипт запущен! Фикс картинок (дрон/авто) и точных хэштегов активен.")

# =====================================================================
# НАСТРОЙКИ КЛЮЧЕЙ И КАНАЛА
# =====================================================================
GEMINI_API_KEY = "AIzaSyDDgx_jz_XLcXoZUvtdVEHsRCsU4KoxfJo"
GROQ_API_KEY = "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"
TELEGRAM_BOT_TOKEN = "8958417923:AAGfk4HUxUyNDj9y6SV8YcIs8fp4ky9s31M"
TELEGRAM_CHANNEL_ID = "@AI1INSIDE" 

TOPIC = "Самые громкие, удивительные, шокирующие или хайповые новости и события в мире за последние 24 часа. Интересные гаджеты, безумные рекорды, сенсации интернета, поп-культура и шоу, которые бурно обсуждают обычные люди"
PUBLISH_INTERVAL = 3600  # 1 час
HISTORY_FILE = "published_history.txt"

def clean_markdown_for_html(text):
    text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', text)
    text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', text)
    text = text.replace('`', '')
    return text

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return [line.strip() for line in f.readlines() if line.strip()]
    return []

def save_to_history(title):
    history = load_history()
    history.append(title)
    if len(history) > 30:
        history = history[-30:]
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        for item in history:
            f.write(f"{item}\n")

def run_content_pipeline():
    print("\n====================================================")
    print("[⚡] ЗАПУСК ИСПРАВЛЕННОГО КОНВЕЙЕРА (ACCURATE PROMPT & TAGS)")
    print("====================================================")
    
    try:
        from google import genai
        from google.genai import types
        gemini_client = genai.Client(api_key=GEMINI_API_KEY)
        bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN)
    except Exception as e:
        print(f"[❌] Ошибка библиотек: {e}")
        return

    groq_url = "https://api.groq.com/openai/v1/chat/completions"
    groq_headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }

    past_news = load_history()
    ignored_topics_str = ", ".join(past_news[-10:]) if past_news else "ничего"

    # -----------------------------------------------------------------
    # МОДУЛЬ 1: Текст новости
    # -----------------------------------------------------------------
    print("[🤖 М1] Поиск уникальной новости...")
    base_news_text = ""
    try:
        news_prompt = (
            f"Используя живой поиск Google, найди ОДНО самое свежее, громкое и интересное событие в мире за последние 24 часа по теме: '{TOPIC}'.\n"
            f"КРИТИЧЕСКИ ВАЖНО: Полностью проигнорируй следующие темы: [{ignored_topics_str}]. Найди абсолютно новую тему!\n"
            "Напиши сочный пост для Telegram на русском языке. Стиль — живой, как у крутого блогера.\n"
            "ВАЖНО: Текст должен быть коротким (максимум 500 символов)! Разбей на абзацы, добавь эмодзи, выдели главное **жирным**."
        )
        gemini_resp = gemini_client.models.generate_content(
            model='gemini-2.5-flash', contents=news_prompt,
            config=types.GenerateContentConfig(tools=[{"google_search": {}}], temperature=0.9)
        )
        base_news_text = gemini_resp.text
        print("[📝 М1 ОК] Текст получен через Gemini!")
    except Exception as e:
        print(f"[⚠️ М1] Резервный запуск Groq...")
        try:
            groq_news_prompt = (
                f"Напиши сочный пост для Telegram на тему: '{TOPIC}'. "
                f"СТРОГО ЗАПРЕЩЕНО писать про: [{ignored_topics_str}].\n"
                "Пиши на русском языке, коротко (максимум 500 символов). Выдели ключевые слова **жирным**."
            )
            data_news = {"model": "llama-3.3-70b-specdec", "messages": [{"role": "user", "content": groq_news_prompt}], "temperature": 0.9}
            res = requests.post(groq_url, json=data_news, headers=groq_headers, timeout=20)
            base_news_text = res.json()['choices'][0]['message']['content'].strip()
        except Exception as critical_e:
            print(f"[❌] Полный блэкаут текста: {critical_e}")
            return

    try:
        first_line = base_news_text.split('\n')[0].replace("💥", "").strip()
        if len(first_line) > 5:
            save_to_history(first_line[:60])
    except:
        pass

    # -----------------------------------------------------------------
    # МОДУЛЬ 2: Промпт для картинок (СТРОГИЙ ФОКУС НА ОБЪЕКТЕ)
    # -----------------------------------------------------------------
    print("[🤖 М2] Создание точного промпта для Flux...")
    fallback_keywords = base_news_text.split('\n')[0].replace("💥", "")[:50]
    image_prompt = f"Modern high-tech scene illustrating: {fallback_keywords}"
    try:
        img_generation_prompt = (
            "You are a precise prompt engineer for Flux image generator. Analyze the provided news text.\n"
            "1. Identify the main physical object, device, vehicle, or invention (e.g., if the text mentions a drone named Blackbird, the object is a drone; if it mentions a racing car Hydromax, the object is a racing car).\n"
            "2. Describe this specific object in a realistic environment matching the news (e.g., a drone flying fast in the sky, or a hydrogen racing car speeding on a salt flat).\n"
            "CRITICAL: Do not include abstract metaphors, random robots, or human portraits unless they are the main subject of the news.\n"
            "Output ONLY ONE descriptive sentence in English. No quotes, no intro text.\n"
            f"News text: {base_news_text}"
        )
        data = {"model": "llama-3.1-8b-instant", "messages": [{"role": "user", "content": img_generation_prompt}], "temperature": 0.1}
        groq_resp = requests.post(groq_url, json=data, headers=groq_headers, timeout=15)
        if groq_resp.status_code == 200:
            raw_prompt = groq_resp.json()['choices'][0]['message']['content'].strip().replace('"', '').replace("'", "")
            raw_prompt = re.sub(r'[а-яА-Я]+', '', raw_prompt)
            
            # Навешиваем сильный допинг фотореализма на конкретный объект
            image_prompt = f"A professional photorealistic crisp shot of {raw_prompt}, high octane render, 8k resolution, highly detailed, dramatic cinematic lighting, masterpiece, sharp focus, award-winning photography style"
            print(f"[✏️ М2 ОК] Точный промпт готов: {image_prompt}")
    except Exception as e:
        print(f"[⚠️ М2] Ошибка промпта: {e}")

    # -----------------------------------------------------------------
    # МОДУЛЬ 3: Интерактив + ТОЧНЫЕ ТЕМАТИЧЕСКИЕ ХЭШТЕГИ
    # -----------------------------------------------------------------
    print("[🤖 М3] Генерация интерактива и точных хэштегов...")
    additional_text = "\n\n<blockquote>🤔 Что думаете по этому поводу?</blockquote>\n\n#новости #технологии #тренды"
    try:
        interactive_prompt = (
            "На основе предоставленного текста новости сгенерируй строго две строки ответа для Telegram по правилам:\n"
            "Строка 1: Один короткий вовлекающий вопрос для читателей канала (начни с эмодзи).\n"
            "Строка 2: Ровно 3-4 точных хэштега на русском языке, Отражающих СУТЬ новости. Один из хэштегов ОБЯЗАН содержать название объекта или бренда из новости (например, если новость про авто Hydromax: #hydromax #авто #технологии; если про дрон Blackbird: #blackbird #дроны #рекорд). Пиши их строго в нижнем регистре через пробел.\n"
            "Никаких кавычек, вводных слов или системных сообщений! Только эти две строки.\n"
            f"Текст новости: {base_news_text}"
        )
        data3 = {"model": "llama-3.1-8b-instant", "messages": [{"role": "user", "content": interactive_prompt}], "temperature": 0.2}
        groq_resp3 = requests.post(groq_url, json=data3, headers=groq_headers, timeout=15)
        if groq_resp3.status_code == 200:
            lines = groq_resp3.json()['choices'][0]['message']['content'].strip().split('\n')
            lines = [l.strip() for l in lines if l.strip()]
            
            if len(lines) >= 2:
                question_part = lines[0].replace('"', '').replace("'", "")
                tags_part = lines[1].lower()
                
                if "#" not in tags_part:
                    tags_part = "#новости #технологии #хайп"
                    
                additional_text = f"\n\n<blockquote>{question_part}</blockquote>\n\n{tags_part}"
                print("[🏷️ М3 ОК] Блок интерактива и правильных хэштегов собран!")
    except Exception as e:
        print(f"[⚠️ М3] Ошибка интерактива: {e}")

    # -----------------------------------------------------------------
    # МОДУЛЬ 4: Стабильный генератор Flux и Публикация
    # -----------------------------------------------------------------
    print("[🚀 М4] Генерация арта Flux...")
    final_post_text = clean_markdown_for_html(base_news_text + additional_text)
    local_image_path = "temp_post_img.jpg"
    image_saved = False

    try:
        clean_engine_prompt = requests.utils.quote(image_prompt)
        img_url = f"https://image.pollinations.ai/p/{clean_engine_prompt}?width=1024&height=576&nologo=true&model=flux"
        
        img_resp = requests.get(img_url, timeout=40)
        if img_resp.status_code == 200 and len(img_resp.content) > 5000:
            with open(local_image_path, "wb") as f:
                f.write(img_resp.content)
            print("[💾 М4 ОК] Картинка успешно скачана!")
            image_saved = True
    except Exception as e:
        print(f"[❌ М4] Ошибка скачивания: {e}")

    print(f"[📤] Публикация в {TELEGRAM_CHANNEL_ID}...")
    try:
        if image_saved and os.path.exists(local_image_path):
            with open(local_image_path, "rb") as photo_file:
                bot.send_photo(chat_id=TELEGRAM_CHANNEL_ID, photo=photo_file, caption=final_post_text[:1010], parse_mode='HTML')
            print("[🎉🎉🎉] ПОБЕДА! Пост опубликован с точными данными!")
            os.remove(local_image_path)
        else:
            bot.send_message(chat_id=TELEGRAM_CHANNEL_ID, text=final_post_text, parse_mode='HTML')
    except Exception as e:
        print(f"[❌ Ошибка отправки]: {e}")
        if os.path.exists(local_image_path): os.remove(local_image_path)

if __name__ == "__main__":
    print("[УСПЕХ] Скрипт полностью скорректирован. Запуск...")
    run_content_pipeline()
    while True:
        print(f"\n[⏳] Сон на {PUBLISH_INTERVAL // 3600} ч...")
        time.sleep(PUBLISH_INTERVAL)
        try: run_content_pipeline()
        except Exception as err: print(f"[🚨] Ошибка: {err}"); time.sleep(60)
