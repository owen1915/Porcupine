from flask import Flask, jsonify, render_template_string
from flask_cors import CORS
import json
import os
from datetime import datetime

app = Flask(__name__)
CORS(app)

# Use absolute path - same directory as this script
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DASHBOARD_DATA_FILE = os.path.join(SCRIPT_DIR, 'jarvis_data.json')

# Dashboard HTML template
DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Jarvis Dashboard</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
            min-height: 100vh;
            padding: 20px;
            color: white;
        }
        
        .container {
            max-width: 1600px;
            margin: 0 auto;
        }
        
        .header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 25px;
        }
        
        h1 {
            font-size: 2.5em;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
            background: linear-gradient(90deg, #e94560, #ff6b6b);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }
        
        .clock {
            font-size: 2em;
            font-weight: 300;
            color: #a0a0a0;
        }
        
        .grid {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 20px;
        }
        
        @media (max-width: 1200px) {
            .grid {
                grid-template-columns: repeat(2, 1fr);
            }
        }
        
        @media (max-width: 768px) {
            .grid {
                grid-template-columns: 1fr;
            }
        }
        
        .card {
            background: rgba(255, 255, 255, 0.05);
            backdrop-filter: blur(10px);
            border-radius: 15px;
            padding: 20px;
            box-shadow: 0 8px 32px rgba(0,0,0,0.2);
            border: 1px solid rgba(255, 255, 255, 0.1);
            transition: transform 0.3s ease, box-shadow 0.3s ease;
        }
        
        .card:hover {
            transform: translateY(-3px);
            box-shadow: 0 12px 40px rgba(0,0,0,0.3);
        }
        
        .card h2 {
            margin-bottom: 15px;
            font-size: 1.2em;
            color: #e94560;
            border-bottom: 1px solid rgba(233, 69, 96, 0.3);
            padding-bottom: 10px;
            text-transform: uppercase;
            letter-spacing: 1px;
        }
        
        .weather-main {
            display: flex;
            align-items: center;
            gap: 20px;
            margin-bottom: 15px;
        }
        
        .weather-temp {
            font-size: 3em;
            font-weight: bold;
            color: #fff;
        }
        
        .weather-desc {
            font-size: 1.2em;
            color: #a0a0a0;
        }
        
        .weather-details {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 10px;
            margin-top: 15px;
        }
        
        .weather-detail {
            background: rgba(255,255,255,0.05);
            padding: 10px;
            border-radius: 8px;
            text-align: center;
        }
        
        .weather-detail-label {
            font-size: 0.8em;
            color: #888;
        }
        
        .weather-detail-value {
            font-size: 1.1em;
            font-weight: bold;
        }
        
        .now-playing {
            display: flex;
            align-items: center;
            gap: 15px;
            padding: 15px;
            background: linear-gradient(135deg, rgba(233, 69, 96, 0.2), rgba(255, 107, 107, 0.1));
            border-radius: 12px;
            border: 1px solid rgba(233, 69, 96, 0.3);
        }
        
        .music-icon {
            width: 50px;
            height: 50px;
            background: rgba(233, 69, 96, 0.3);
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.5em;
            font-weight: bold;
            color: #e94560;
        }
        
        .music-icon.playing {
            animation: pulse 1.5s infinite;
        }
        
        @keyframes pulse {
            0%, 100% { transform: scale(1); opacity: 1; }
            50% { transform: scale(1.05); opacity: 0.8; }
        }
        
        .music-info {
            flex: 1;
        }
        
        .music-title {
            font-size: 1.2em;
            font-weight: bold;
            color: #fff;
        }
        
        .music-status {
            font-size: 0.9em;
            color: #4ade80;
            margin-top: 5px;
        }
        
        .music-status.stopped {
            color: #888;
        }
        
        .item {
            background: rgba(255, 255, 255, 0.05);
            padding: 12px;
            margin: 8px 0;
            border-radius: 10px;
            border-left: 3px solid #e94560;
            transition: background 0.2s;
        }
        
        .item:hover {
            background: rgba(255, 255, 255, 0.08);
        }
        
        .item.submitted {
            border-left-color: #4ade80;
            opacity: 0.7;
        }
        
        .item-title {
            font-weight: 600;
            color: #fff;
            margin-bottom: 5px;
        }
        
        .item-subtitle {
            font-size: 0.85em;
            color: #888;
        }
        
        .item-time {
            font-size: 0.85em;
            color: #e94560;
            margin-top: 5px;
        }
        
        .announcement-item {
            background: rgba(255, 255, 255, 0.05);
            padding: 12px;
            margin: 8px 0;
            border-radius: 10px;
            border-left: 3px solid #fbbf24;
        }
        
        .announcement-item:hover {
            background: rgba(255, 255, 255, 0.08);
        }
        
        .announcement-title {
            font-weight: 600;
            color: #fff;
            margin-bottom: 5px;
        }
        
        .announcement-course {
            font-size: 0.85em;
            color: #fbbf24;
        }
        
        .announcement-date {
            font-size: 0.8em;
            color: #888;
            margin-top: 5px;
        }
        
        .news-item {
            padding: 12px;
            margin: 8px 0;
            background: rgba(255, 255, 255, 0.05);
            border-radius: 10px;
            cursor: pointer;
            transition: background 0.2s;
        }
        
        .news-item:hover {
            background: rgba(255, 255, 255, 0.1);
        }
        
        .news-item a {
            color: #fff;
            text-decoration: none;
        }
        
        .news-item a:hover {
            color: #e94560;
        }
        
        .news-title {
            font-weight: 500;
            line-height: 1.4;
        }
        
        .news-date {
            font-size: 0.8em;
            color: #888;
            margin-top: 5px;
        }
        
        .recommendation {
            margin-top: 15px;
            padding: 12px;
            background: rgba(74, 222, 128, 0.1);
            border-radius: 8px;
            border-left: 3px solid #4ade80;
            color: #4ade80;
        }
        
        .no-data {
            text-align: center;
            padding: 30px;
            color: #666;
        }
        
        .refresh-time {
            text-align: center;
            margin-top: 20px;
            color: #555;
            font-size: 0.85em;
        }
        
        .loading {
            text-align: center;
            padding: 20px;
            color: #666;
        }
        
        /* Scrollable cards */
        .scrollable {
            max-height: 300px;
            overflow-y: auto;
        }
        
        .scrollable::-webkit-scrollbar {
            width: 6px;
        }
        
        .scrollable::-webkit-scrollbar-track {
            background: rgba(255,255,255,0.05);
            border-radius: 3px;
        }
        
        .scrollable::-webkit-scrollbar-thumb {
            background: rgba(233, 69, 96, 0.5);
            border-radius: 3px;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>PORCUPINE</h1>
            <div class="clock" id="clock"></div>
        </div>
        
        <div class="grid">
            <!-- Weather Card -->
            <div class="card">
                <h2>Weather - Blacksburg</h2>
                <div id="weather-content" class="loading">Loading...</div>
            </div>
            
            <!-- Now Playing Card -->
            <div class="card">
                <h2>Now Playing</h2>
                <div id="music-content" class="loading">Loading...</div>
            </div>
            
            <!-- News Card -->
            <div class="card">
                <h2>News</h2>
                <div id="news-content" class="scrollable loading">Loading...</div>
            </div>
            
            <!-- Assignments Card -->
            <div class="card">
                <h2>Upcoming Assignments</h2>
                <div id="assignments-content" class="scrollable loading">Loading...</div>
            </div>
            
            <!-- Calendar Card -->
            <div class="card">
                <h2>This Week</h2>
                <div id="calendar-content" class="scrollable loading">Loading...</div>
            </div>
            
            <!-- Announcements Card -->
            <div class="card">
                <h2>Canvas Announcements</h2>
                <div id="announcements-content" class="scrollable loading">Loading...</div>
            </div>
        </div>
        
        <div class="refresh-time" id="refresh-time">Last updated: Never</div>
    </div>
    
    <script>
        function updateClock() {
            const now = new Date();
            const options = { 
                weekday: 'short', 
                month: 'short', 
                day: 'numeric',
                hour: 'numeric',
                minute: '2-digit',
                hour12: true
            };
            document.getElementById('clock').textContent = now.toLocaleDateString('en-US', options);
        }
        
        setInterval(updateClock, 1000);
        updateClock();
        
        async function fetchData(endpoint) {
            try {
                const response = await fetch(`/api/${endpoint}`);
                return await response.json();
            } catch (error) {
                console.error(`Error fetching ${endpoint}:`, error);
                return { error: `Failed to load ${endpoint}` };
            }
        }
        
        async function updateWeather() {
            const data = await fetchData('weather');
            const content = document.getElementById('weather-content');
            
            if (data.error) {
                content.innerHTML = `<div class="no-data">${data.error}</div>`;
                return;
            }
            
            let html = `
                <div class="weather-main">
                    <div class="weather-temp">${Math.round(data.temp)}F</div>
                    <div class="weather-desc">${data.description}</div>
                </div>
                <div class="weather-details">
                    <div class="weather-detail">
                        <div class="weather-detail-label">Feels Like</div>
                        <div class="weather-detail-value">${Math.round(data.feels_like)}F</div>
                    </div>
                    <div class="weather-detail">
                        <div class="weather-detail-label">Humidity</div>
                        <div class="weather-detail-value">${data.humidity}%</div>
                    </div>
                    <div class="weather-detail">
                        <div class="weather-detail-label">Wind</div>
                        <div class="weather-detail-value">${data.wind_speed} mph</div>
                    </div>
                </div>
            `;
            
            if (data.recommendation) {
                html += `<div class="recommendation">${data.recommendation}</div>`;
            }
            
            content.innerHTML = html;
        }
        
        async function updateMusic() {
            const data = await fetchData('music');
            const content = document.getElementById('music-content');
            
            const iconClass = data.playing ? 'playing' : '';
            const statusClass = data.playing ? '' : 'stopped';
            const statusText = data.playing ? 'Now Playing' : 'Paused';
            const iconText = data.playing ? '>' : '||';
            
            content.innerHTML = `
                <div class="now-playing">
                    <div class="music-icon ${iconClass}">${iconText}</div>
                    <div class="music-info">
                        <div class="music-title">${data.title || 'Nothing playing'}</div>
                        <div class="music-status ${statusClass}">${statusText}</div>
                    </div>
                </div>
            `;
        }
        
        async function updateNews() {
            const data = await fetchData('news');
            const content = document.getElementById('news-content');
            
            if (data.error) {
                content.innerHTML = `<div class="no-data">${data.error}</div>`;
                return;
            }
            
            if (!data.headlines || data.headlines.length === 0) {
                content.innerHTML = '<div class="no-data">No news available</div>';
                return;
            }
            
            let html = '';
            data.headlines.forEach(item => {
                html += `
                    <div class="news-item">
                        <a href="${item.url}" target="_blank" rel="noopener">
                            <div class="news-title">${item.title}</div>
                        </a>
                        <div class="news-date">${item.date || ''}</div>
                    </div>
                `;
            });
            
            content.innerHTML = html;
        }
        
        async function updateAssignments() {
            const data = await fetchData('assignments');
            const content = document.getElementById('assignments-content');
            
            if (data.error) {
                content.innerHTML = `<div class="no-data">${data.error}</div>`;
                return;
            }
            
            if (!data.assignments || data.assignments.length === 0) {
                content.innerHTML = '<div class="no-data">No upcoming assignments!</div>';
                return;
            }
            
            let html = '';
            data.assignments.forEach(a => {
                const submittedClass = a.submitted ? 'submitted' : '';
                const submittedText = a.submitted ? ' [done]' : '';
                html += `
                    <div class="item ${submittedClass}">
                        <div class="item-title">${a.name}${submittedText}</div>
                        <div class="item-subtitle">${a.course}</div>
                        <div class="item-time">${a.due}</div>
                    </div>
                `;
            });
            
            content.innerHTML = html;
        }
        
        async function updateCalendar() {
            const data = await fetchData('calendar');
            const content = document.getElementById('calendar-content');
            
            if (data.error) {
                content.innerHTML = `<div class="no-data">${data.error}</div>`;
                return;
            }
            
            if (!data.events || data.events.length === 0) {
                content.innerHTML = '<div class="no-data">No events this week</div>';
                return;
            }
            
            let html = '';
            data.events.forEach(e => {
                html += `
                    <div class="item">
                        <div class="item-title">${e.summary}</div>
                        <div class="item-time">${e.time}</div>
                    </div>
                `;
            });
            
            content.innerHTML = html;
        }
        
        async function updateAnnouncements() {
            const data = await fetchData('announcements');
            const content = document.getElementById('announcements-content');
            
            if (data.error) {
                content.innerHTML = `<div class="no-data">${data.error}</div>`;
                return;
            }
            
            if (!data.announcements || data.announcements.length === 0) {
                content.innerHTML = '<div class="no-data">No recent announcements</div>';
                return;
            }
            
            let html = '';
            data.announcements.forEach(a => {
                html += `
                    <div class="announcement-item">
                        <div class="announcement-title">${a.title}</div>
                        <div class="announcement-course">${a.course}</div>
                        <div class="announcement-date">${a.date}</div>
                    </div>
                `;
            });
            
            content.innerHTML = html;
        }
        
        async function updateAll() {
            await Promise.all([
                updateWeather(),
                updateMusic(),
                updateNews(),
                updateAssignments(),
                updateCalendar(),
                updateAnnouncements()
            ]);
            
            document.getElementById('refresh-time').textContent = 
                `Last updated: ${new Date().toLocaleTimeString()}`;
        }
        
        // Update on load
        updateAll();
        
        // Auto-refresh every 5 seconds for music, 30 seconds for everything else
        setInterval(updateMusic, 5000);
        setInterval(updateAll, 30000);
    </script>
</body>
</html>
"""

def load_data_file():
    """Load data from shared JSON file"""
    try:
        if os.path.exists(DASHBOARD_DATA_FILE):
            with open(DASHBOARD_DATA_FILE, 'r') as f:
                data = json.load(f)
                return data
        else:
            print(f"Data file not found: {DASHBOARD_DATA_FILE}")
    except Exception as e:
        print(f"Error loading data file: {e}")
    return {}

@app.route('/')
def dashboard():
    return render_template_string(DASHBOARD_HTML)

@app.route('/api/weather')
def api_weather():
    data = load_data_file()
    return jsonify(data.get('weather', {"error": "Weather data not available"}))

@app.route('/api/music')
def api_music():
    data = load_data_file()
    return jsonify(data.get('music', {"playing": False, "title": "Nothing playing"}))

@app.route('/api/news')
def api_news():
    data = load_data_file()
    return jsonify(data.get('news', {"error": "News data not available"}))

@app.route('/api/assignments')
def api_assignments():
    data = load_data_file()
    return jsonify(data.get('assignments', {"error": "Assignment data not available"}))

@app.route('/api/calendar')
def api_calendar():
    data = load_data_file()
    return jsonify(data.get('calendar', {"error": "Calendar data not available"}))

@app.route('/api/announcements')
def api_announcements():
    data = load_data_file()
    return jsonify(data.get('announcements', {"error": "Announcements data not available"}))

@app.route('/api/status')
def api_status():
    if os.path.exists(DASHBOARD_DATA_FILE):
        data = load_data_file()
        return jsonify({
            "connected": True,
            "last_updated": data.get('last_updated', 'Unknown'),
            "file_path": DASHBOARD_DATA_FILE
        })
    return jsonify({
        "connected": False,
        "error": f"Data file not found at {DASHBOARD_DATA_FILE}"
    })

if __name__ == '__main__':
    print("=" * 50)
    print("Starting Jarvis Dashboard")
    print("=" * 50)
    print(f"Data file: {DASHBOARD_DATA_FILE}")
    print("")
    print("Dashboard: http://localhost:5000")
    print("=" * 50)
    app.run(host='0.0.0.0', port=5000, debug=False)