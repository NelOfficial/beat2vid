import telebot
from moviepy import ImageClip, AudioFileClip, VideoFileClip, vfx
import os
import logging
import time
import random
import re
import requests
import warnings
from duckduckgo_search import DDGS
from telebot.types import InputMediaPhoto

warnings.filterwarnings("ignore", category=RuntimeWarning, module='duckduckgo_search')
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

TOKEN = 'TOKEN HERE'
bot = telebot.TeleBot(TOKEN)
users_data = {}

FIXED_PROXY = "http://login:pass:ip:port" 
PROXY_LIST_URL = "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt"

def get_proxies():
    if FIXED_PROXY:
        return [FIXED_PROXY]
    try:
        response = requests.get(PROXY_LIST_URL, timeout=10)
        if response.status_code == 200:
            return response.text.strip().split('\n')
    except:
        pass
    return []

def clean_file(path):
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except Exception as e:
            logging.error(f"failed to delete {path}: {e}")

def get_clean_title(file_name):
    if not file_name:
        return ""
    name = os.path.splitext(file_name)[0]
    
    # remove stuff in brackets and parentheses
    name = re.sub(r'\(.*?\)|\[.*?\]', '', name)
    # remove technical combinations (words with digits inside)
    name = re.sub(r'\b\w*\d\w*\b', '', name)
    # remove standalone key signatures (e.g. Abmaj, Gmin)
    name = re.sub(r'\b[A-G](#|b)?(min|maj|m)?\b', '', name, flags=re.IGNORECASE)
    # remove common technical words
    name = re.sub(r'\b(prod|beat|free|type|instrumental|wav|mp3|exclusive|lease|key|bpm)\b', '', name, flags=re.IGNORECASE)
    # replace separators with spaces
    name = name.replace('_', ' ').replace('-', ' ')
    
    return " ".join(name.split()).strip()

def sanitize_query(text):
    if not text:
        return ""
    
    # remove newlines
    text = text.replace('\n', ' ').replace('\r', ' ')
    # remove mentions (@username)
    text = re.sub(r'@\S+', '', text)
    # remove technical clusters (words with digits inside)
    text = re.sub(r'\b\w*\d\w*\b', '', text)
    # remove key patterns
    text = re.sub(r'\b[A-G](#|b)?(min|maj|m)?\b', '', text, flags=re.IGNORECASE)
    # remove special chars except spaces/alphanumeric
    text = re.sub(r'[^\w\s]', '', text)
    
    return " ".join(text.split()).strip()

@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.send_message(message.chat.id, "send audio")
    users_data[message.chat.id] = {}

@bot.message_handler(content_types=['audio'])
def handle_audio(message):
    chat_id = message.chat.id
    if chat_id in users_data:
        clean_file(users_data[chat_id].get('audio'))
        clean_file(users_data[chat_id].get('visual'))

    file_name = message.audio.file_name
    users_data[chat_id] = {
        'audio': None, 
        'visual': None, 
        'is_gif': False, 
        'title': file_name or f"beat_{message.message_id}"
    }

    try:
        bot.send_message(chat_id, "downloading audio")
        file_info = bot.get_file(message.audio.file_id)
        downloaded_file = bot.download_file(file_info.file_path)

        path = f"audio_{chat_id}_{message.message_id}.mp3"
        with open(path, 'wb') as f:
            f.write(downloaded_file)

        users_data[chat_id]['audio'] = path
        
        bot.send_message(chat_id, "searching pics")
        
        try:
            beat_title = sanitize_query(get_clean_title(file_name))
            tags = sanitize_query(message.caption) if message.caption else ""
            
            queries = []
            if tags and beat_title:
                queries.append(f"{beat_title} {tags} aesthetic visualizer")
                queries.append(f"{tags} background")
            elif tags:
                queries.append(f"{tags} aesthetic visualizer")
            else:
                queries.append(f"{beat_title} aesthetic background")

            results = []
            proxy_list = get_proxies()
            if not FIXED_PROXY: random.shuffle(proxy_list)
            
            search_start_time = time.time()
            limit_reached = False

            for query in queries:
                if not query or len(results) >= 3 or limit_reached: continue
                
                success = False
                attempts = 1 if FIXED_PROXY else 5
                
                for _ in range(attempts): 
                    if time.time() - search_start_time > 15:
                        limit_reached = True
                        break
                        
                    proxy = FIXED_PROXY if FIXED_PROXY else f"http://{random.choice(proxy_list)}"
                    
                    try:
                        with DDGS(proxy=proxy, timeout=7) as ddgs:
                            search_results = [r for r in ddgs.images(query, max_results=3)]
                            if search_results:
                                results.extend(search_results)
                                success = True
                                break
                    except Exception as e:
                        logging.warning(f"proxy {proxy} error: {e}")
                        if FIXED_PROXY: break 
                        continue
                
                if limit_reached: break
                time.sleep(random.uniform(0.3, 0.7))

            if limit_reached and not results:
                bot.send_message(chat_id, "search too long send pic yourself")
            elif results:
                final_results = results[:3]
                media = [InputMediaPhoto(res['image']) for res in final_results]
                bot.send_media_group(chat_id, media)
                bot.send_message(chat_id, "choose or send your own pic or gif")
            else:
                bot.send_message(chat_id, "nothing found send pic or gif")
        except Exception as e:
            logging.error(f"search error: {e}")
            bot.send_message(chat_id, "search error send pic or gif")

    except Exception as e:
        logging.error(f"audio error: {e}")
        bot.send_message(chat_id, "audio download error")

@bot.message_handler(content_types=['photo', 'animation', 'document'])
def handle_visual(message):
    chat_id = message.chat.id
    if chat_id not in users_data or not users_data[chat_id].get('audio'):
        bot.send_message(chat_id, "send audio first")
        return

    try:
        is_gif = False
        file_id = None
        ext = ".jpg"

        if message.content_type == 'photo':
            file_id = message.photo[-1].file_id
        elif message.content_type == 'animation':
            file_id = message.animation.file_id
            is_gif = True
            ext = ".mp4"
        elif message.content_type == 'document' and message.document.mime_type in ['image/gif', 'video/mp4']:
            file_id = message.document.file_id
            is_gif = True
            ext = ".gif" if "gif" in message.document.mime_type else ".mp4"

        if not file_id:
            bot.send_message(chat_id, "need pic or gif")
            return

        file_info = bot.get_file(file_id)
        downloaded_file = bot.download_file(file_info.file_path)
        path = f"visual_{chat_id}_{message.message_id}{ext}"
        
        with open(path, 'wb') as f:
            f.write(downloaded_file)

        users_data[chat_id]['visual'] = path
        users_data[chat_id]['is_gif'] = is_gif
        
        bot.send_message(chat_id, "type duration and beat start time in sec (e.g 30 15, 0 60)")

    except Exception as e:
        logging.error(f"visual error: {e}")
        bot.send_message(chat_id, "file error")

@bot.message_handler(func=lambda message: True)
def handle_render(message):
    chat_id = message.chat.id
    data = users_data.get(chat_id)
    
    if not data or not data.get('visual'):
        bot.send_message(chat_id, "send audio and visual first")
        return

    audio_clip = None
    visual_clip = None
    final_video = None
    out_path = None

    try:
        audio_clip = AudioFileClip(data['audio'])
        total_audio_len = audio_clip.duration

        text = message.text.lower().split()
        start_time = 0
        
        if text[0] == 'full' or text[0] == '0':
            duration = total_audio_len
            if len(text) > 1:
                try:
                    start_time = float(text[1])
                except:
                    start_time = 0
        else:
            try:
                duration = float(text[0])
                if len(text) > 1: start_time = float(text[1])
            except:
                bot.send_message(chat_id, "invalid format")
                return

        start_time = min(start_time, total_audio_len - 1)
        end_time = min(start_time + duration, total_audio_len)
        final_duration = end_time - start_time

        bot.send_message(chat_id, f"rendering {int(final_duration)}s")

        audio_clip = audio_clip.subclipped(start_time, end_time)

        if data['is_gif']:
            visual_clip = VideoFileClip(data['visual'])
            if visual_clip.h > 720:
                visual_clip = visual_clip.resized(height=720)
            visual_clip = vfx.loop(visual_clip, duration=final_duration)
            fps = min(visual_clip.fps or 24, 24)
        else:
            visual_clip = ImageClip(data['visual']).with_duration(final_duration)
            if visual_clip.h > 720:
                visual_clip = visual_clip.resized(height=720)
            fps = 1

        final_video = visual_clip.with_audio(audio_clip)
        
        clean_name = "".join([c for c in data['title'] if c.isalnum() or c in (' ', '.', '_')]).strip()
        out_path = f"{os.path.splitext(clean_name)[0]}_{message.message_id}.mp4"

        final_video.write_videofile(
            out_path,
            fps=fps,
            codec="libx264",
            audio_codec="aac",
            logger=None,
            preset="ultrafast"
        )

        with open(out_path, 'rb') as f:
            bot.send_video(chat_id, f)

    except Exception as e:
        logging.error(f"render error: {e}")
        bot.send_message(chat_id, "render error")
        
    finally:
        if final_video: final_video.close()
        if visual_clip: visual_clip.close()
        if audio_clip: audio_clip.close()

        if data:
            clean_file(data.get('audio'))
            clean_file(data.get('visual'))
        if out_path: clean_file(out_path)
        
        users_data.pop(chat_id, None)
        bot.send_message(chat_id, "done")

if __name__ == '__main__':
    logging.info("bot started")
    bot.infinity_polling(timeout=10, long_polling_timeout=5)
