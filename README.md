# Porcupine Voice Assistant

A voice-controlled assistant for Virginia Tech students with dashboard integration.

## Dependencies

### Python Packages (Required)
Install the following Python packages using pip:

```bash
pip install numpy pyaudio pvporcupine requests openai flask flask-cors
```

### Optional Python Packages
For additional features:

- Google Calendar integration: `pip install google-api-python-client google-auth-oauthlib`
- Canvas integration: `pip install canvasapi`

### System Dependencies
The application requires the following system tools:

- `mpg123` - Audio playback
- `ffmpeg` - Audio processing
- `yt-dlp` - YouTube audio downloading
- `alsa-utils` (for `amixer` command) - Volume control

Install on Ubuntu/Debian:
```bash
sudo apt-get update
sudo apt-get install mpg123 ffmpeg yt-dlp alsa-utils
```

### API Keys
Create a `.env` file in the project root with the following environment variables:

```
OPENAI_API_KEY=your_openai_api_key_here
PICOVOICE_ACCESS_KEY=your_picovoice_access_key_here
```

Optional API keys:
```
OPENWEATHER_API_KEY=your_openweather_api_key_here
CANVAS_API_TOKEN=your_canvas_api_token_here
```

### Google Calendar Setup (Optional)
1. Enable the Google Calendar API in the Google Cloud Console
2. Download `credentials.json` and place it in the project root
3. Run the application once to authenticate

## Usage

1. Ensure all dependencies are installed and API keys are configured
2. Run the main voice assistant: `python tts.py`
3. Run the dashboard server: `python dashboard.py`
4. Access the dashboard at http://localhost:5000

## Features

- Voice wake word detection
- Text-to-speech responses
- Music playback from YouTube
- Weather information
- Calendar integration
- Canvas assignments and grades
- News headlines
- Volume control
