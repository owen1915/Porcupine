import os
import time
import uuid
import wave
import json
import threading
import subprocess
import signal
import numpy as np
import pyaudio
import pvporcupine
import requests
import xml.etree.ElementTree as ET
from openai import OpenAI
from datetime import datetime, timedelta

try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    import pickle
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False
    print("Google Calendar libraries not installed. Calendar features disabled.")

try:
    from canvasapi import Canvas
    CANVAS_AVAILABLE = True
except ImportError:
    CANVAS_AVAILABLE = False
    print("Canvas API not installed. Run: pip install canvasapi")

def load_env_file(filepath=".env"):
    if os.path.exists(filepath):
        with open(filepath, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    key, _, value = line.partition('=')
                    if key and value:
                        os.environ[key.strip()] = value.strip()

load_env_file()

def signal_handler(sig, frame):
    global current_speak_process, current_song_process
    print("\nShutting down assistant...")
    if current_speak_process:
        try:
            os.killpg(os.getpgid(current_speak_process.pid), signal.SIGTERM)
        except:
            pass
    if current_song_process:
        try:
            os.killpg(os.getpgid(current_song_process.pid), signal.SIGTERM)
        except:
            pass
    exit(0)

signal.signal(signal.SIGINT, signal_handler)

WAKE_WORD = "porcupine"
SAMPLE_RATE = 16000
CHANNELS = 1
SILENCE_THRESHOLD = 500
SILENCE_CHUNKS_REQUIRED = 16
GOOGLE_SCOPES = ['https://www.googleapis.com/auth/calendar.readonly']
CANVAS_API_URL = "https://canvas.vt.edu"
WEATHER_LOCATION = "Blacksburg,VA,US"

# Use absolute path for dashboard data file (same directory as this script)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DASHBOARD_DATA_FILE = os.path.join(SCRIPT_DIR, 'jarvis_data.json')

if not os.environ.get("OPENAI_API_KEY"):
    print("Please set the OPENAI_API_KEY environment variable.")
    exit(1)

if not os.environ.get("PICOVOICE_ACCESS_KEY"):
    print("Please set the PICOVOICE_ACCESS_KEY environment variable.")
    exit(1)

client = OpenAI()
pa = pyaudio.PyAudio()

current_speak_process = None
current_song_process = None
current_volume = 80
calendar_service = None
canvas = None

# Music state - use a dict so it's easier to manage atomically
music_state = {
    "playing": False,
    "title": "Nothing playing",
    "artist": ""
}
music_lock = threading.Lock()

# Lock for file operations
file_lock = threading.Lock()

def set_music_state(playing, title="Nothing playing", artist=""):
    """Thread-safe way to update music state"""
    global music_state
    with music_lock:
        music_state = {
            "playing": playing,
            "title": title,
            "artist": artist
        }
    print(f"Music state changed: playing={playing}, title={title}")
    save_music_only()

def get_music_data():
    """Thread-safe way to get music state"""
    with music_lock:
        return music_state.copy()

def init_canvas():
    global canvas
    if not CANVAS_AVAILABLE:
        print("Canvas API not installed. Run: pip install canvasapi")
        return None
    canvas_token = os.environ.get("CANVAS_API_TOKEN")
    if not canvas_token:
        print("Canvas API token not found in .env")
        return None
    try:
        canvas = Canvas(CANVAS_API_URL, canvas_token)
        canvas.get_current_user()
        print("Canvas connected successfully")
        return canvas
    except Exception as e:
        print(f"Could not connect to Canvas: {e}")
        return None

def init_google_calendar():
    global calendar_service
    if not GOOGLE_AVAILABLE:
        print("Google Calendar libraries not installed. Skipping calendar setup.")
        return None
    creds = None
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists('credentials.json'):
                print("Warning: credentials.json not found. Google Calendar won't work.")
                return None
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', GOOGLE_SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)
    try:
        calendar_service = build('calendar', 'v3', credentials=creds)
        print("Google Calendar connected successfully")
        return calendar_service
    except Exception as e:
        print(f"Could not connect to Google Calendar: {e}")
        return None

def get_calendar_events():
    if not calendar_service:
        return "Calendar not connected."
    try:
        now = datetime.utcnow()
        today_start = datetime(now.year, now.month, now.day).isoformat() + 'Z'
        today_end = (datetime(now.year, now.month, now.day) + timedelta(days=1)).isoformat() + 'Z'
        events_result = calendar_service.events().list(
            calendarId='primary',
            timeMin=today_start,
            timeMax=today_end,
            singleEvents=True,
            orderBy='startTime'
        ).execute()
        events = events_result.get('items', [])
        if not events:
            return "You have no events scheduled for today."
        event_list = []
        for event in events:
            start = event['start'].get('dateTime', event['start'].get('date'))
            summary = event.get('summary', 'Untitled event')
            if 'T' in start:
                time_obj = datetime.fromisoformat(start.replace('Z', '+00:00'))
                time_str = time_obj.strftime('%I:%M %p')
                event_list.append(f"{summary} at {time_str}")
            else:
                event_list.append(f"{summary} (all day)")
        return "Today's schedule: " + ", ".join(event_list)
    except Exception as e:
        print(f"Error getting calendar events: {e}")
        return "Error retrieving calendar events."

def get_canvas_assignments(days_ahead=7):
    if not canvas:
        return "Canvas not connected."
    try:
        user = canvas.get_current_user()
        courses = user.get_courses(enrollment_state='active')
        assignments = []
        now = datetime.now()
        cutoff = now + timedelta(days=days_ahead)
        for course in courses:
            try:
                course_assignments = course.get_assignments()
                for assignment in course_assignments:
                    if hasattr(assignment, 'due_at') and assignment.due_at:
                        due_date = datetime.strptime(assignment.due_at, '%Y-%m-%dT%H:%M:%SZ')
                        if now <= due_date <= cutoff:
                            assignments.append({
                                'name': assignment.name,
                                'course': course.name,
                                'due': due_date,
                                'submitted': hasattr(assignment, 'has_submitted_submissions') and assignment.has_submitted_submissions
                            })
            except:
                continue
        if not assignments:
            return f"No assignments due in the next {days_ahead} days."
        assignments.sort(key=lambda x: x['due'])
        result = f"You have {len(assignments)} assignment{'s' if len(assignments) != 1 else ''} due:\n"
        for a in assignments[:5]:
            due_str = a['due'].strftime('%A at %I:%M %p')
            status = " (submitted)" if a['submitted'] else ""
            result += f"- {a['name']} for {a['course']}, due {due_str}{status}\n"
        return result.strip()
    except Exception as e:
        print(f"Error getting Canvas assignments: {e}")
        return "Error retrieving Canvas assignments."

def get_canvas_grades():
    if not canvas:
        return "Canvas not connected."
    try:
        user = canvas.get_current_user()
        courses = user.get_courses(enrollment_state='active')
        grades = []
        for course in courses:
            try:
                enrollments = course.get_enrollments()
                for enrollment in enrollments:
                    if hasattr(enrollment, 'grades') and enrollment.grades:
                        current_grade = enrollment.grades.get('current_grade', 'N/A')
                        current_score = enrollment.grades.get('current_score', 'N/A')
                        if current_grade and current_grade != 'N/A':
                            grades.append(f"{course.name}: {current_grade} ({current_score}%)")
            except:
                continue
        if not grades:
            return "No grades available yet."
        return "Your current grades:\n" + "\n".join(grades)
    except Exception as e:
        print(f"Error getting Canvas grades: {e}")
        return "Error retrieving Canvas grades."

def get_weather():
    api_key = os.environ.get("OPENWEATHER_API_KEY")
    if not api_key:
        return "Weather API key not set."
    try:
        weather_url = f"http://api.openweathermap.org/data/2.5/weather?q={WEATHER_LOCATION}&appid={api_key}&units=imperial"
        weather_response = requests.get(weather_url, timeout=5)
        if weather_response.status_code != 200:
            return "Could not get weather information."
        weather_data = weather_response.json()
        temp = weather_data['main']['temp']
        feels_like = weather_data['main']['feels_like']
        desc = weather_data['weather'][0]['description']
        humidity = weather_data['main']['humidity']
        wind_speed = weather_data['wind']['speed']
        result = f"Current weather in Blacksburg: {desc}, {temp}°F (feels like {feels_like}°F). "
        result += f"Humidity {humidity}%, wind {wind_speed} mph. "
        if temp < 40:
            result += "\nIt's cold! Wear a heavy jacket."
        elif temp < 60:
            result += "\nBring a jacket."
        if 'rain' in desc.lower() or 'drizzle' in desc.lower():
            result += "\nDon't forget an umbrella!"
        return result
    except Exception as e:
        print(f"Weather error: {e}")
        return "Error getting weather information."

def search_web(query):
    try:
        url = f"https://api.duckduckgo.com/?q={query}&format=json"
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            data = response.json()
            answer = data.get('Answer', '')
            if answer:
                return answer
            abstract = data.get('AbstractText', '')
            if abstract:
                return abstract
            related = data.get('RelatedTopics', [])
            if related and len(related) > 0:
                first_topic = related[0]
                if isinstance(first_topic, dict):
                    text = first_topic.get('Text', '')
                    if text:
                        return text
            return "I couldn't find specific information on that."
        else:
            return "Search failed."
    except Exception as e:
        print(f"Search error: {e}")
        return "I had trouble searching for that information."

def set_volume(volume_level):
    global current_volume
    try:
        volume_level = max(0, min(100, int(volume_level)))
        current_volume = volume_level
        subprocess.run(['amixer', 'sset', 'Master', f'{volume_level}%'], 
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"Volume set to {volume_level}%")
        return f"Volume set to {volume_level}%"
    except Exception as e:
        print(f"Error setting volume: {e}")
        return "Could not adjust volume"

def lower_volume_temporarily():
    subprocess.run(['amixer', 'sset', 'Master', '15%'], 
                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def restore_volume():
    global current_volume
    subprocess.run(['amixer', 'sset', 'Master', f'{current_volume}%'], 
                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def save_dashboard_data():
    """Save all dashboard data to JSON file"""
    data = {
        "weather": get_weather_data(),
        "music": get_music_data(),
        "assignments": get_assignments_data(),
        "calendar": get_calendar_data(),
        "announcements": get_announcements_data(),
        "news": get_news_data(),
        "last_updated": datetime.now().isoformat()
    }
    try:
        with file_lock:
            with open(DASHBOARD_DATA_FILE, 'w') as f:
                json.dump(data, f, indent=2)
        print(f"Dashboard data updated: {DASHBOARD_DATA_FILE}")
    except Exception as e:
        print(f"Error saving dashboard data: {e}")

def save_music_only():
    """Quick save just the music data (for responsiveness)"""
    try:
        with file_lock:
            # Load existing data
            data = {}
            if os.path.exists(DASHBOARD_DATA_FILE):
                try:
                    with open(DASHBOARD_DATA_FILE, 'r') as f:
                        content = f.read()
                        if content.strip():
                            data = json.loads(content)
                except (json.JSONDecodeError, IOError):
                    pass
            
            # Update just music
            data["music"] = get_music_data()
            data["last_updated"] = datetime.now().isoformat()
            
            with open(DASHBOARD_DATA_FILE, 'w') as f:
                json.dump(data, f, indent=2)
    except Exception as e:
        print(f"Error saving music data: {e}")

def get_weather_data():
    try:
        api_key = os.environ.get("OPENWEATHER_API_KEY")
        if not api_key:
            return {"error": "Weather API not configured"}
        weather_url = f"http://api.openweathermap.org/data/2.5/weather?q=Blacksburg,VA,US&appid={api_key}&units=imperial"
        response = requests.get(weather_url, timeout=5)
        if response.status_code != 200:
            return {"error": "Could not fetch weather"}
        data = response.json()
        recommendation = ""
        desc = data['weather'][0]['description'].lower()
        temp = data['main']['temp']
        if temp < 40:
            recommendation = "It's cold! Wear a heavy jacket."
        elif temp < 60:
            recommendation = "Bring a jacket."
        if 'rain' in desc or 'drizzle' in desc:
            recommendation += " Don't forget an umbrella!"
        return {
            "temp": data['main']['temp'],
            "feels_like": data['main']['feels_like'],
            "description": data['weather'][0]['description'].title(),
            "humidity": data['main']['humidity'],
            "wind_speed": data['wind']['speed'],
            "recommendation": recommendation.strip(),
            "alerts": []
        }
    except Exception as e:
        return {"error": f"Weather unavailable: {str(e)}"}

def get_news_data():
    """Fetch news headlines from NPR RSS feed"""
    try:
        # NPR News RSS feed - reliable and no API key needed
        response = requests.get("https://feeds.npr.org/1001/rss.xml", timeout=10)
        if response.status_code != 200:
            return {"error": "Could not fetch news"}
        
        root = ET.fromstring(response.content)
        headlines = []
        
        for item in root.findall('.//item')[:3]:
            title = item.find('title')
            link = item.find('link')
            pub_date = item.find('pubDate')
            
            if title is not None:
                headline = {
                    "title": title.text,
                    "url": link.text if link is not None else "",
                    "date": pub_date.text[:16] if pub_date is not None else ""
                }
                headlines.append(headline)
        
        return {"headlines": headlines}
    except Exception as e:
        print(f"News fetch error: {e}")
        return {"error": f"News unavailable: {str(e)}"}

def get_announcements_data():
    """Fetch Canvas announcements from active courses"""
    if not canvas:
        return {"error": "Canvas not connected"}
    try:
        user = canvas.get_current_user()
        courses = user.get_courses(enrollment_state='active')
        announcements = []
        
        for course in courses:
            try:
                # Get discussion topics that are announcements
                discussions = course.get_discussion_topics(only_announcements=True)
                for announcement in discussions:
                    posted_at = None
                    if hasattr(announcement, 'posted_at') and announcement.posted_at:
                        try:
                            posted_at = datetime.strptime(announcement.posted_at, '%Y-%m-%dT%H:%M:%SZ')
                            # Only get announcements from last 14 days
                            if (datetime.now() - posted_at).days > 14:
                                continue
                            posted_str = posted_at.strftime('%b %d')
                        except:
                            posted_str = ""
                    else:
                        posted_str = ""
                    
                    announcements.append({
                        'title': announcement.title,
                        'course': course.name,
                        'date': posted_str,
                        'posted_at': posted_at.isoformat() if posted_at else ""
                    })
            except Exception as e:
                continue
        
        # Sort by date, newest first
        announcements.sort(key=lambda x: x.get('posted_at', ''), reverse=True)
        return {"announcements": announcements[:10]}
    except Exception as e:
        return {"error": f"Could not fetch announcements: {str(e)}"}

def get_assignments_data():
    if not canvas:
        return {"error": "Canvas not connected"}
    try:
        user = canvas.get_current_user()
        courses = user.get_courses(enrollment_state='active')
        assignments = []
        now = datetime.now()
        cutoff = now + timedelta(days=7)
        for course in courses:
            try:
                course_assignments = course.get_assignments()
                for assignment in course_assignments:
                    if hasattr(assignment, 'due_at') and assignment.due_at:
                        due_date = datetime.strptime(assignment.due_at, '%Y-%m-%dT%H:%M:%SZ')
                        if now <= due_date <= cutoff:
                            assignments.append({
                                'name': assignment.name,
                                'course': course.name,
                                'due': due_date.strftime('%A, %B %d at %I:%M %p'),
                                'submitted': hasattr(assignment, 'has_submitted_submissions') and assignment.has_submitted_submissions
                            })
            except:
                continue
        assignments.sort(key=lambda x: x['due'])
        return {"assignments": assignments[:10]}
    except Exception as e:
        return {"error": f"Could not fetch assignments: {str(e)}"}

def get_calendar_data():
    if not calendar_service:
        return {"error": "Calendar not connected"}
    try:
        now = datetime.utcnow()
        week_end = now + timedelta(days=7)
        events_result = calendar_service.events().list(
            calendarId='primary',
            timeMin=now.isoformat() + 'Z',
            timeMax=week_end.isoformat() + 'Z',
            singleEvents=True,
            orderBy='startTime',
            maxResults=20
        ).execute()
        events = []
        for event in events_result.get('items', []):
            start = event['start'].get('dateTime', event['start'].get('date'))
            summary = event.get('summary', 'Untitled')
            if 'T' in start:
                time_obj = datetime.fromisoformat(start.replace('Z', '+00:00'))
                time_str = time_obj.strftime('%A, %B %d at %I:%M %p')
            else:
                time_str = datetime.fromisoformat(start).strftime('%A, %B %d (All day)')
            events.append({'summary': summary, 'time': time_str})
        return {"events": events}
    except Exception as e:
        return {"error": f"Could not fetch calendar: {str(e)}"}

def update_dashboard_thread():
    print("Saving initial dashboard data...")
    save_dashboard_data()
    while True:
        time.sleep(30)
        save_dashboard_data()

tools = [
    {"type": "function", "function": {"name": "search_web", "description": "Search the web", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "get_calendar_events", "description": "Get today's calendar", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "get_canvas_assignments", "description": "Get Canvas assignments", "parameters": {"type": "object", "properties": {"days_ahead": {"type": "integer"}}}}},
    {"type": "function", "function": {"name": "get_canvas_grades", "description": "Get Canvas grades", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "get_weather", "description": "Get weather for Blacksburg", "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "play_song", "description": "Play a song", "parameters": {"type": "object", "properties": {"song_name": {"type": "string"}}, "required": ["song_name"]}}},
    {"type": "function", "function": {"name": "set_volume", "description": "Set volume", "parameters": {"type": "object", "properties": {"volume_level": {"type": "integer"}}, "required": ["volume_level"]}}}
]

def record_audio(filename):
    stream = pa.open(format=pyaudio.paInt16, channels=CHANNELS, rate=SAMPLE_RATE, input=True, frames_per_buffer=1024)
    frames = []
    silent_chunks = 0
    max_chunks = int(SAMPLE_RATE / 1024 * 12)
    chunk_count = 0
    while chunk_count < max_chunks:
        data = stream.read(1024, exception_on_overflow=False)
        frames.append(data)
        audio = np.frombuffer(data, dtype=np.int16)
        if np.abs(audio).mean() < SILENCE_THRESHOLD:
            silent_chunks += 1
            if silent_chunks > SILENCE_CHUNKS_REQUIRED:
                break
        else:
            silent_chunks = 0
        chunk_count += 1
    stream.stop_stream()
    stream.close()
    wf = wave.open(filename, "wb")
    wf.setnchannels(CHANNELS)
    wf.setsampwidth(pa.get_sample_size(pyaudio.paInt16))
    wf.setframerate(SAMPLE_RATE)
    wf.writeframes(b"".join(frames))
    wf.close()

def transcribe(filename):
    with open(filename, "rb") as f:
        result = client.audio.transcriptions.create(model="whisper-1", file=f)
    return result.text.strip()

def play_song(song_name):
    global current_song_process
    
    # Stop any existing song first
    if current_song_process:
        print("Stopping previous song")
        try:
            os.killpg(os.getpgid(current_song_process.pid), signal.SIGTERM)
            current_song_process.wait(timeout=2)
        except:
            pass
        current_song_process = None
        time.sleep(0.3)
    
    # Set state IMMEDIATELY before starting thread
    set_music_state(True, song_name)
    
    def _play():
        global current_song_process
        try:
            cmd = f"yt-dlp -f 'bestaudio[ext=m4a]/bestaudio' --no-playlist --max-downloads 1 -o - 'ytsearch1:{song_name}' | ffmpeg -i - -f mp3 -ab 128k - 2>/dev/null | mpg123 -q -"
            current_song_process = subprocess.Popen(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=os.setsid)
            current_song_process.wait()
            current_song_process = None
            # Song finished naturally
            set_music_state(False)
        except Exception as e:
            print(f"Error playing song: {e}")
            current_song_process = None
            set_music_state(False)
    
    threading.Thread(target=_play, daemon=True).start()
    return "__SILENT__"

def stop_music():
    """Stop currently playing music and update dashboard"""
    global current_song_process
    if current_song_process:
        try:
            os.killpg(os.getpgid(current_song_process.pid), signal.SIGTERM)
        except:
            pass
        current_song_process = None
    set_music_state(False)
    restore_volume()

def ask_llm(prompt):
    messages = [{"role": "system", "content": "You are Jarvis, a helpful voice assistant for a Virginia Tech student. Keep responses concise."}, {"role": "user", "content": prompt}]
    response = client.chat.completions.create(model="gpt-4o", messages=messages, tools=tools, tool_choice="auto")
    message = response.choices[0].message
    if message.tool_calls:
        tool_call = message.tool_calls[0]
        function_name = tool_call.function.name
        args = json.loads(tool_call.function.arguments)
        print(f"Calling: {function_name} with {args}")
        if function_name == "search_web":
            result = search_web(args['query'])
        elif function_name == "get_calendar_events":
            result = get_calendar_events()
        elif function_name == "get_canvas_assignments":
            result = get_canvas_assignments(args.get('days_ahead', 7))
        elif function_name == "get_canvas_grades":
            result = get_canvas_grades()
        elif function_name == "get_weather":
            result = get_weather()
        elif function_name == "play_song":
            return play_song(args['song_name'])
        elif function_name == "set_volume":
            set_volume(args['volume_level'])
            return "__SILENT__"
        else:
            result = "Unknown function."
        messages.append(message)
        messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": result})
        response2 = client.chat.completions.create(model="gpt-4o", messages=messages)
        return response2.choices[0].message.content.strip()
    return message.content.strip()

def speak(text):
    global current_speak_process
    def _speak():
        global current_speak_process
        out = f"speech_{uuid.uuid4()}.mp3"
        with client.audio.speech.with_streaming_response.create(model="tts-1", voice="onyx", input=text, speed=1.1) as response:
            response.stream_to_file(out)
        current_speak_process = subprocess.Popen(["mpg123", out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=os.setsid)
        current_speak_process.wait()
        os.remove(out)
        current_speak_process = None
        if current_song_process:
            restore_volume()
    threading.Thread(target=_speak, daemon=True).start()

def listen_loop():
    global current_speak_process, current_song_process
    porcupine = pvporcupine.create(access_key=os.environ["PICOVOICE_ACCESS_KEY"], keywords=[WAKE_WORD])
    stream = pa.open(format=pyaudio.paInt16, channels=1, rate=porcupine.sample_rate, input=True, frames_per_buffer=porcupine.frame_length)
    print("Jarvis ready - say the wake word")
    while True:
        pcm = stream.read(porcupine.frame_length, exception_on_overflow=False)
        pcm = np.frombuffer(pcm, dtype=np.int16)
        if porcupine.process(pcm) >= 0:
            print("Wake word detected")
            
            # Check music state properly
            current_music = get_music_data()
            song_was_playing = current_music["playing"]
            
            if song_was_playing:
                lower_volume_temporarily()
            if current_speak_process:
                try:
                    os.killpg(os.getpgid(current_speak_process.pid), signal.SIGTERM)
                except:
                    pass
                current_speak_process = None
            record_audio("input.wav")
            try:
                text = transcribe("input.wav")
                print("You:", text)
                if text.strip().lower() == "stop":
                    stop_music()
                    continue
                if not text:
                    speak("I didn't catch that.")
                    continue
                answer = ask_llm(text)
                print("Jarvis:", answer)
                text_lower = text.lower()
                is_music_command = "play" in text_lower
                is_volume_command = any(w in text_lower for w in ["volume", "louder", "quieter"])
                if song_was_playing and current_song_process and not is_music_command and not is_volume_command:
                    stop_music()
                if answer and answer != "__SILENT__":
                    speak(answer)
                elif song_was_playing and current_song_process:
                    time.sleep(0.5)
                    restore_volume()
            except Exception as e:
                print("Error:", e)
                speak("Something went wrong.")

if __name__ == "__main__":
    init_google_calendar()
    init_canvas()
    
    # Start dashboard updater in background (does initial save there)
    print("Starting dashboard updater in background...")
    threading.Thread(target=update_dashboard_thread, daemon=True).start()
    
    # Start listening immediately
    listen_loop()